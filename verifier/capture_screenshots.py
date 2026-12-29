#!/usr/bin/env python3
"""对真实构建后的页面重出全套证据截图（Edge headless，1440×900）。

用法：
    python verifier/capture_screenshots.py --worktree . --output evidence/screenshots

脚本会：启动候选后端（临时 SQLite + 固定时钟）、驱动真实页面、对每个状态做 DOM 断言、
写 manifest.json（caption/断言/尺寸/sha256），并检查所有截图 sha256 互不相同。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright


def free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def wait_text(page, testid: str, text: str, timeout: int = 15000):
    page.wait_for_function(
        "(args) => { const el = document.querySelector('[data-testid=\"' + args.testid + '\"]'); "
        "return !!el && el.textContent.includes(args.text); }",
        arg={"testid": testid, "text": text},
        timeout=timeout,
    )


def png_size(data: bytes) -> tuple[int, int]:
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worktree", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--output", default=None)
    args = parser.parse_args()

    worktree = Path(args.worktree).resolve()
    output = (
        Path(args.output).resolve()
        if args.output
        else (worktree / "evidence" / "screenshots").resolve()
    )
    output.mkdir(parents=True, exist_ok=True)
    for old in output.glob("*.png"):
        old.unlink()

    port = free_port()
    tmp = Path(tempfile.mkdtemp(prefix="fixloop-shots-"))
    database = tmp / "shots.db"
    env = os.environ.copy()
    env["FIXLOOP_DATABASE_URL"] = "sqlite:///" + database.as_posix()
    env["FIXLOOP_SEED"] = "1"
    env["FIXLOOP_NOW"] = "2026-12-21T06:00:00Z"
    env["PYTHONUTF8"] = "1"
    log_path = tmp / "uvicorn.log"
    log_file = open(log_path, "w", encoding="utf-8")
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "fixloop.main:create_app",
            "--factory",
            "--app-dir",
            str(worktree / "workspace" / "backend"),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=str(worktree / "workspace"),
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        deadline = time.time() + 40
        ready = False
        while time.time() < deadline:
            if process.poll() is not None:
                break
            try:
                with urllib.request.urlopen(base_url + "/api/health", timeout=2) as response:
                    if response.status == 200:
                        ready = True
                        break
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                time.sleep(0.3)
        if not ready:
            log_file.flush()
            raise RuntimeError(
                "候选应用未能启动：\n" + log_path.read_text(encoding="utf-8", errors="replace")
            )

        entries = []
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            context = browser.new_context(
                viewport={"width": 1440, "height": 900}, locale="zh-CN"
            )
            page = context.new_page()
            page_errors = []
            page.on("pageerror", lambda error: page_errors.append(str(error)))

            def reset_to_list():
                page.goto(base_url, wait_until="domcontentloaded")
                page.wait_for_selector('[data-testid="order-row"]')
                page.evaluate("window.scrollTo(0, 0)")

            def search(code: str):
                page.fill('[data-testid="search-input"]', code)
                page.click('[data-testid="search-submit"]')
                wait_text(page, "pagination-summary", "共 1 条")
                page.evaluate("window.scrollTo(0, 0)")

            def shoot(name: str, caption: str, assertions: list[str], expected: dict):
                page.evaluate("window.scrollTo(0, 0)")
                path = output / name
                page.screenshot(path=str(path), full_page=False)
                data = path.read_bytes()
                width, height = png_size(data)
                entries.append(
                    {
                        "file": name,
                        "caption": caption,
                        "assertions": assertions,
                        "expected": expected,
                        "width": width,
                        "height": height,
                        "bytes": len(data),
                        "sha256": hashlib.sha256(data).hexdigest(),
                    }
                )

            def scroll_drawer_bottom():
                page.locator('[data-testid="detail-drawer"]').evaluate(
                    "el => el.scrollTo(0, el.scrollHeight)"
                )
                page.wait_for_timeout(120)

            # 01 主视图：SLA=已超时 的 12 条，第 1 页 8 行
            reset_to_list()
            page.select_option('[data-testid="sla-filter"]', "breached")
            wait_text(page, "pagination-summary", "共 12 条")
            assert page.locator('[data-testid="order-row"]').count() == 8
            assert page.inner_text('[data-testid="summary-total"]') == "12"
            assert page.input_value('[data-testid="sla-filter"]') == "breached"
            assert set(page.locator('[data-testid="order-sla"]').all_inner_texts()) == {"已超时"}
            shoot(
                "01-dashboard-breached.png",
                "主视图：SLA 筛选为「已超时」，汇总 12 条、第一页 8 行；SLA 徽标全部为中文「已超时」。",
                ["summary-total=12", "sla-filter=breached", "order-row count=8", "order-sla all=已超时"],
                {"summary_total": "12", "sla_filter": "breached", "rows": 8},
            )

            # 02 列表：SLA=已超时 + 搜索「空调」→ 3 条
            page.fill('[data-testid="search-input"]', "空调")
            page.click('[data-testid="search-submit"]')
            wait_text(page, "pagination-summary", "共 3 条")
            assert page.locator('[data-testid="order-row"]').count() == 3
            assert page.input_value('[data-testid="sla-filter"]') == "breached"
            statuses = page.locator('[data-testid="order-status"]').all_inner_texts()
            assert statuses == ["待处理", "待处理", "已完成"]
            shoot(
                "02-dashboard-search.png",
                "列表：SLA「已超时」+ 搜索「空调」得到 3 条；筛选条件在搜索后保留，状态均为中文。",
                ["summary=3", "sla-filter=breached", "search=空调", "statuses=待处理/待处理/已完成"],
                {"total": "3", "statuses": statuses},
            )

            # 03 详情：WO-1007 费用明细（会员优惠、优惠券）
            reset_to_list()
            search("WO-1007")
            page.click('[data-testid="order-row"]')
            page.wait_for_selector('[data-testid="detail-title"]')
            wait_text(page, "quote-total", "¥578.05")
            assert page.inner_text('[data-testid="quote-member-discount"]') == "¥7.95"
            assert page.inner_text('[data-testid="quote-coupon"]') == "¥0.00"
            assert page.inner_text('[data-testid="detail-sla-state"]') == "已超时"
            assert page.inner_text('[data-testid="quote-locked"]') == ""
            scroll_drawer_bottom()
            shoot(
                "03-order-drawer-quote.png",
                "详情抽屉（滚动到底部）：WO-1007 费用五行（备件 ¥427.00 / 工时 ¥159.00 / 会员优惠 ¥7.95 / 优惠券 ¥0.00 / 合计 ¥578.05）；DOM 同时断言 SLA 已超时。",
                ["quote-total=¥578.05", "quote-member-discount=¥7.95", "quote-coupon=¥0.00", "detail-sla-state=已超时"],
                {"quote_total": "¥578.05", "member_discount": "¥7.95", "coupon": "¥0.00"},
            )

            # 04 添加备件成功：预占后费用刷新
            page.select_option('[data-testid="add-part-select"]', "1")
            page.fill('[data-testid="add-part-qty"]', "1")
            page.click('[data-testid="add-part-submit"]')
            wait_text(page, "toast", "备件已添加")
            wait_text(page, "quote-total", "¥616.05")
            assert page.inner_text('[data-testid="quote-parts"]') == "¥465.00"
            assert page.locator('[data-testid="part-line"]').count() == 3
            assert page.locator('[data-testid="parts-error"]').inner_text() == ""
            scroll_drawer_bottom()
            shoot(
                "04-order-part-added.png",
                "详情抽屉：WO-1007 添加「空调滤网 ×1」成功，toast「备件已添加」，备件行 3 行，合计刷新为 ¥616.05。",
                ["toast=备件已添加", "quote-parts=¥465.00", "quote-total=¥616.05", "part-line=3"],
                {"quote_parts": "¥465.00", "quote_total": "¥616.05", "part_lines": 3},
            )

            # 05 库存不足：错误留在详情
            page.click('[data-testid="drawer-close"]')
            page.wait_for_selector('[data-testid="toast"]', state="detached", timeout=6000)
            page.click('[data-testid="filters-reset"]')
            wait_text(page, "pagination-summary", "共 16 条")
            search("WO-1001")
            page.click('[data-testid="order-row"]')
            page.wait_for_selector('[data-testid="detail-title"]')
            wait_text(page, "quote-total", "¥344.00")
            page.select_option('[data-testid="add-part-select"]', "7")
            page.fill('[data-testid="add-part-qty"]', "3")
            page.click('[data-testid="add-part-submit"]')
            wait_text(page, "parts-error", "库存不足，请调整数量")
            assert page.locator('[data-testid="detail-drawer"]').count() == 1
            assert page.locator('[data-testid="toast"]').count() == 0
            assert page.inner_text('[data-testid="quote-total"]') == "¥344.00"
            scroll_drawer_bottom()
            shoot(
                "05-insufficient-stock.png",
                "详情抽屉：WO-1001 添加「风扇电机 ×3」超过可用量 2，parts-error 显示中文「库存不足，请调整数量」，抽屉保持打开且无成功提示。",
                ["parts-error=库存不足，请调整数量", "drawer=open", "toast count=0", "quote-total=¥344.00"],
                {"parts_error": "库存不足，请调整数量", "drawer_open": True, "toast": 0},
            )

            # 06 完成工单：价格锁定
            page.click('[data-testid="drawer-close"]')
            page.click('[data-testid="filters-reset"]')
            wait_text(page, "pagination-summary", "共 16 条")
            search("WO-1009")
            page.click('[data-testid="order-row"]')
            page.wait_for_selector('[data-testid="detail-title"]')
            wait_text(page, "quote-total", "¥226.00")
            page.click('[data-testid="action-complete"]')
            wait_text(page, "toast", "工单已更新")
            page.wait_for_selector('[data-testid="detail-drawer"]', state="detached")
            wait_text(page, "order-status", "已完成")
            page.click('[data-testid="order-row"]')
            page.wait_for_selector('[data-testid="detail-title"]')
            wait_text(page, "quote-locked", "价格已锁定")
            wait_text(page, "quote-total", "¥226.00")
            assert page.inner_text('[data-testid="detail-status"]') == "已完成"
            scroll_drawer_bottom()
            shoot(
                "06-completed-locked-quote.png",
                "详情抽屉（滚动到底部）：WO-1009 完成维修后重新打开，quote-locked 显示「价格已锁定」，合计仍为 ¥226.00；DOM 同时断言状态为已完成。",
                ["toast=工单已更新", "detail-status=已完成", "quote-locked=价格已锁定", "quote-total=¥226.00"],
                {"detail_status": "已完成", "quote_locked": "价格已锁定", "quote_total": "¥226.00"},
            )

            # 07 连点添加备件：浏览器内同步双 click，仅一次请求
            page.click('[data-testid="drawer-close"]')
            page.click('[data-testid="filters-reset"]')
            wait_text(page, "pagination-summary", "共 16 条")
            search("WO-1001")
            page.click('[data-testid="order-row"]')
            page.wait_for_selector('[data-testid="detail-title"]')
            wait_text(page, "quote-total", "¥344.00")
            page.select_option('[data-testid="add-part-select"]', "8")
            page.fill('[data-testid="add-part-qty"]', "1")
            page.evaluate(
                "() => { const button = document.querySelector('[data-testid=\"add-part-submit\"]'); "
                "button.click(); button.click(); }"
            )
            wait_text(page, "toast", "备件已添加")
            wait_text(page, "quote-total", "¥387.00")
            page.wait_for_timeout(400)
            assert page.inner_text('[data-testid="quote-total"]') == "¥387.00"
            names = page.locator('[data-testid="part-line"]').all_inner_texts()
            assert sum("进水阀" in name for name in names) == 1
            assert page.locator('[data-testid="part-line"]').count() == 3
            scroll_drawer_bottom()
            shoot(
                "07-double-click-single-reserve.png",
                "详情抽屉：WO-1001 同步连点两次「添加备件」只预占一次，进水阀仅 1 行，合计 ¥387.00（未重复计费）。",
                ["toast=备件已添加", "quote-total=¥387.00", "进水阀行=1", "part-line=3"],
                {"quote_total": "¥387.00", "water_valve_lines": 1},
            )

            # 08 翻页保留 SLA 筛选
            page.click('[data-testid="drawer-close"]')
            page.click('[data-testid="filters-reset"]')
            wait_text(page, "pagination-summary", "共 16 条")
            page.select_option('[data-testid="sla-filter"]', "breached")
            wait_text(page, "pagination-summary", "共 12 条")
            page.click('[data-testid="page-next"]')
            wait_text(page, "pagination-summary", "第 2 / 2 页")
            assert page.input_value('[data-testid="sla-filter"]') == "breached"
            assert page.locator('[data-testid="order-row"]').count() == 4
            shoot(
                "08-pagination-keeps-filter.png",
                "列表：SLA「已超时」下翻到第 2 / 2 页，SLA 筛选保留，本页 4 行。",
                ["summary=12", "page=2/2", "sla-filter=breached", "rows=4"],
                {"total": "12", "page": "2/2", "sla_filter": "breached", "rows": 4},
            )

            context.close()
            browser.close()

        hashes = [entry["sha256"] for entry in entries]
        if len(set(hashes)) != len(hashes):
            raise RuntimeError("截图 sha256 出现重复")
        manifest = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "base_url": base_url,
            "viewport": {"width": 1440, "height": 900},
            "browser": "Microsoft Edge (Chromium), headless, channel=msedge",
            "clock": "FIXLOOP_NOW=2026-12-21T06:00:00Z",
            "page_errors": page_errors,
            "screenshots": entries,
            "unique_sha256": len(set(hashes)),
            "count": len(entries),
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps({"count": len(entries), "unique_sha256": len(set(hashes)), "output": str(output)}, ensure_ascii=False))
        return 0
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
        log_file.close()


if __name__ == "__main__":
    raise SystemExit(main())
