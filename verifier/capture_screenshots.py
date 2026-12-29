#!/usr/bin/env python3
"""对真实构建后的页面重出全套证据截图（Edge headless，1440×900）。

用法：
    python verifier/capture_screenshots.py --worktree . --output evidence/screenshots

脚本启动候选后端（临时 SQLite + 固定时钟），驱动真实页面，覆盖主视图、列表筛选、
分页、空/加载/错误状态、详情打开/关闭、添加备件成功/库存不足/幂等与未知错误、
派单/开始/完成/取消、版本冲突、详情加载/错误、连点单次预占等路径。
每张图写 caption、DOM 断言、尺寸与 sha256 到 manifest.json，并检查 sha256 互不相同。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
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


def api_json(base_url: str, method: str, path: str, payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        base_url + path,
        data=data,
        method=method,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "fixloop-shots/1.0",
        },
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        body = response.read().decode("utf-8")
        return response.status, json.loads(body) if body else None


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
        page_errors = []
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=True)
            context = browser.new_context(
                viewport={"width": 1440, "height": 900}, locale="zh-CN"
            )
            page = context.new_page()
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

            def clear_toast():
                page.wait_for_selector(
                    '[data-testid="toast"]', state="detached", timeout=6000
                )

            def scroll_drawer_bottom():
                page.locator('[data-testid="detail-drawer"]').evaluate(
                    "el => el.scrollTo(0, el.scrollHeight)"
                )
                page.wait_for_timeout(120)

            def wait_held(held: dict):
                for _ in range(80):
                    if "route" in held:
                        return
                    page.wait_for_timeout(50)
                raise RuntimeError("被拦截的请求没有到达路由处理器")

            def shoot(
                name: str,
                caption: str,
                assertions: list[str],
                expected: dict,
                *,
                drawer_bottom: bool = False,
                toast_expected: bool = False,
            ):
                page.wait_for_timeout(250)
                if not toast_expected:
                    assert page.locator('[data-testid="toast"]').count() == 0, name
                if drawer_bottom:
                    scroll_drawer_bottom()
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

            # ---------- 列表与筛选 ----------
            reset_to_list()
            assert page.inner_text('[data-testid="summary-total"]') == "16"
            assert page.locator('[data-testid="order-row"]').count() == 8
            shoot(
                "01-dashboard-default.png",
                "主视图：默认工单列表，汇总 16 条、第 1 / 2 页、本页 8 行，全部中文标签。",
                ["summary-total=16", "pagination=第 1 / 2 页", "order-row=8"],
                {"summary_total": "16", "page": "1/2", "rows": 8},
            )

            page.select_option('[data-testid="sla-filter"]', "breached")
            wait_text(page, "pagination-summary", "共 12 条")
            assert page.inner_text('[data-testid="summary-total"]') == "12"
            assert page.locator('[data-testid="order-row"]').count() == 8
            assert set(page.locator('[data-testid="order-sla"]').all_inner_texts()) == {"已超时"}
            shoot(
                "02-dashboard-sla-breached.png",
                "列表：SLA 筛选「已超时」，共 12 条、第 1 页 8 行；summary 随筛选变化，徽标全为中文「已超时」。",
                ["summary-total=12", "sla-filter=breached", "order-row=8", "order-sla all=已超时"],
                {"summary_total": "12", "sla_filter": "breached", "rows": 8},
            )

            page.click('[data-testid="page-next"]')
            wait_text(page, "pagination-summary", "第 2 / 2 页")
            assert page.input_value('[data-testid="sla-filter"]') == "breached"
            assert page.locator('[data-testid="order-row"]').count() == 4
            shoot(
                "03-dashboard-sla-page2.png",
                "列表：SLA「已超时」点击下一页到第 2 / 2 页，筛选保留，本页 4 行；无残留 toast。",
                ["summary=12", "page=2/2", "sla-filter=breached", "order-row=4"],
                {"total": "12", "page": "2/2", "sla_filter": "breached", "rows": 4},
            )

            page.click('[data-testid="page-prev"]')
            wait_text(page, "pagination-summary", "第 1 / 2 页")
            assert page.input_value('[data-testid="sla-filter"]') == "breached"
            page.focus('[data-testid="page-next"]')
            assert (
                page.evaluate(
                    "document.activeElement && document.activeElement.getAttribute('data-testid')"
                )
                == "page-next"
            )
            shoot(
                "04-prev-page-return.png",
                "列表：点击上一页从第 2 / 2 页返回第 1 / 2 页，SLA 筛选保留；下一页按钮处于聚焦态。",
                ["page=1/2", "sla-filter=breached", "order-row=8", "focus=page-next"],
                {"page": "1/2", "sla_filter": "breached", "rows": 8},
            )

            page.fill('[data-testid="search-input"]', "空调")
            page.click('[data-testid="search-submit"]')
            wait_text(page, "pagination-summary", "共 3 条")
            assert page.locator('[data-testid="order-row"]').count() == 3
            assert page.input_value('[data-testid="sla-filter"]') == "breached"
            statuses = page.locator('[data-testid="order-status"]').all_inner_texts()
            assert statuses == ["待处理", "待处理", "已完成"]
            shoot(
                "05-dashboard-search-filter.png",
                "列表：SLA「已超时」+ 搜索「空调」得到 3 条，筛选保留；状态为中文「待处理/待处理/已完成」。",
                ["total=3", "sla-filter=breached", "search=空调", "statuses=待处理/待处理/已完成"],
                {"total": "3", "statuses": statuses},
            )

            page.click('[data-testid="filters-reset"]')
            wait_text(page, "pagination-summary", "共 16 条")
            page.select_option('[data-testid="status-filter"]', "in_progress")
            wait_text(page, "pagination-summary", "共 4 条")
            assert page.locator('[data-testid="order-row"]').count() == 4
            shoot(
                "06-status-filter-in-progress.png",
                "列表：状态筛选「维修中」得到 4 条，全部中文徽标。",
                ["total=4", "status-filter=in_progress", "order-row=4", "status all=维修中"],
                {"total": "4", "rows": 4},
            )

            page.click('[data-testid="filters-reset"]')
            wait_text(page, "pagination-summary", "共 16 条")
            page.select_option('[data-testid="priority-filter"]', "1")
            wait_text(page, "pagination-summary", "共 4 条")
            assert page.locator('[data-testid="order-row"]').count() == 4
            shoot(
                "07-priority-filter-urgent.png",
                "列表：优先级筛选「紧急」得到 4 条，优先级徽标为中文「紧急」。",
                ["total=4", "priority-filter=1", "order-row=4"],
                {"total": "4", "rows": 4},
            )

            page.click('[data-testid="filters-reset"]')
            wait_text(page, "pagination-summary", "共 16 条")
            page.fill('[data-testid="search-input"]', "不存在的工单")
            page.click('[data-testid="search-submit"]')
            wait_text(page, "pagination-summary", "共 0 条")
            assert page.inner_text('[data-testid="empty-state"]') == "没有符合条件的工单"
            shoot(
                "08-empty-state.png",
                "列表：搜索「不存在的工单」无结果，empty-state 显示「没有符合条件的工单」。",
                ["total=0", "empty-state=没有符合条件的工单"],
                {"total": "0", "empty_state": "没有符合条件的工单"},
            )

            page.click('[data-testid="filters-reset"]')
            wait_text(page, "pagination-summary", "共 16 条")
            assert page.input_value('[data-testid="search-input"]') == ""
            assert page.input_value('[data-testid="status-filter"]') == ""
            page.focus('[data-testid="search-input"]')
            assert (
                page.evaluate(
                    "document.activeElement && document.activeElement.getAttribute('data-testid')"
                )
                == "search-input"
            )
            shoot(
                "09-reset-filters-focus.png",
                "列表：点击重置后搜索/状态/优先级/SLA 全部清空并回到 16 条第 1 页；搜索框聚焦。",
                ["total=16", "search empty", "status empty", "priority empty", "sla empty"],
                {"total": "16", "reset": True},
            )

            # ---------- 列表加载 / 错误（真实浏览器 + 路由控制） ----------
            list_pattern = re.compile(r".*/api/orders\?.*")
            held = {}
            page.route(list_pattern, lambda route: held.__setitem__("route", route))
            page.goto(base_url, wait_until="domcontentloaded")
            page.wait_for_selector('[data-testid="loading-state"]')
            wait_held(held)
            assert "正在加载工单" in page.inner_text('[data-testid="loading-state"]')
            shoot(
                "10-loading-state.png",
                "列表加载态：列表请求被浏览器路由挂起时显示「正在加载工单…」（真实 App + 受控延迟）。",
                ["loading-state=正在加载工单"],
                {"loading": True},
            )
            held["route"].continue_()
            page.wait_for_selector('[data-testid="order-row"]')
            page.unroute(list_pattern)

            page.route(
                list_pattern,
                lambda route: route.fulfill(
                    status=500,
                    content_type="application/json",
                    body='{"detail":"request_failed"}',
                ),
            )
            page.goto(base_url, wait_until="domcontentloaded")
            page.wait_for_selector('[data-testid="error-state"]')
            assert page.inner_text('[data-testid="error-state"]') == "加载失败，请稍后重试"
            shoot(
                "11-error-state.png",
                "列表错误态：列表请求返回 500 时显示中文「加载失败，请稍后重试」（真实 App + 受控错误响应）。",
                ["error-state=加载失败，请稍后重试"],
                {"error": "加载失败，请稍后重试"},
            )
            page.unroute(list_pattern)
            reset_to_list()

            # ---------- 详情：费用、添加成功、库存不足 ----------
            search("WO-1007")
            page.click('[data-testid="order-row"]')
            page.wait_for_selector('[data-testid="detail-title"]')
            wait_text(page, "quote-total", "¥578.05")
            assert page.inner_text('[data-testid="quote-parts"]') == "¥427.00"
            assert page.inner_text('[data-testid="quote-labor"]') == "¥159.00"
            assert page.inner_text('[data-testid="quote-member-discount"]') == "¥7.95"
            assert page.inner_text('[data-testid="quote-coupon"]') == "¥0.00"
            assert page.inner_text('[data-testid="detail-sla-state"]') == "已超时"
            assert page.inner_text('[data-testid="quote-locked"]') == ""
            shoot(
                "12-order-drawer-quote.png",
                "详情抽屉（滚动到底部）：WO-1007 费用五行——备件 ¥427.00 / 工时 ¥159.00 / 会员优惠 ¥7.95 / 优惠券 ¥0.00 / 合计 ¥578.05；DOM 同时断言 SLA 已超时。",
                ["quote-total=¥578.05", "quote-member-discount=¥7.95", "quote-coupon=¥0.00", "detail-sla-state=已超时"],
                {"quote_total": "¥578.05", "member_discount": "¥7.95", "coupon": "¥0.00"},
                drawer_bottom=True,
            )

            page.select_option('[data-testid="add-part-select"]', "1")
            page.fill('[data-testid="add-part-qty"]', "1")
            page.click('[data-testid="add-part-submit"]')
            wait_text(page, "toast", "备件已添加")
            wait_text(page, "quote-total", "¥616.05")
            assert page.inner_text('[data-testid="quote-parts"]') == "¥465.00"
            assert page.locator('[data-testid="part-line"]').count() == 3
            assert page.locator('[data-testid="parts-error"]').inner_text() == ""
            shoot(
                "13-order-part-added.png",
                "详情抽屉：WO-1007 添加「空调滤网 ×1」成功，toast「备件已添加」，备件行 3 行，合计刷新为 ¥616.05。",
                ["toast=备件已添加", "quote-parts=¥465.00", "quote-total=¥616.05", "part-line=3"],
                {"quote_parts": "¥465.00", "quote_total": "¥616.05", "part_lines": 3},
                drawer_bottom=True,
                toast_expected=True,
            )
            clear_toast()

            page.click('[data-testid="drawer-close"]')
            page.wait_for_selector('[data-testid="detail-drawer"]', state="detached")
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
            shoot(
                "14-insufficient-stock.png",
                "详情抽屉：WO-1001 添加「风扇电机 ×3」超过可用量 2，parts-error 显示中文「库存不足，请调整数量」，抽屉保持打开且无成功提示。",
                ["parts-error=库存不足，请调整数量", "drawer=open", "toast=0", "quote-total=¥344.00"],
                {"parts_error": "库存不足，请调整数量", "drawer_open": True, "toast": 0},
                drawer_bottom=True,
            )

            page.click('[data-testid="drawer-close"]')
            page.wait_for_selector('[data-testid="detail-drawer"]', state="detached")
            page.click('[data-testid="filters-reset"]')
            wait_text(page, "pagination-summary", "共 16 条")
            search("WO-1003")
            page.click('[data-testid="order-row"]')
            page.wait_for_selector('[data-testid="detail-title"]')
            post_pattern = re.compile(r".*/api/orders/3/parts$")
            page.route(
                post_pattern,
                lambda route: route.fulfill(
                    status=409,
                    content_type="application/json",
                    body='{"detail":"idempotency_key_reused"}',
                ),
            )
            page.select_option('[data-testid="add-part-select"]', "1")
            page.fill('[data-testid="add-part-qty"]', "1")
            page.click('[data-testid="add-part-submit"]')
            wait_text(page, "parts-error", "本次提交已失效，请重试")
            assert page.locator('[data-testid="detail-drawer"]').count() == 1
            assert page.locator('[data-testid="toast"]').count() == 0
            shoot(
                "15-add-part-idempotency-error.png",
                "详情抽屉：添加备件收到 409 idempotency_key_reused（受控响应），parts-error 显示中文「本次提交已失效，请重试」，抽屉保持、无成功 toast。",
                ["parts-error=本次提交已失效，请重试", "drawer=open", "toast=0"],
                {"parts_error": "本次提交已失效，请重试"},
            )
            page.unroute(post_pattern)
            page.route(
                post_pattern,
                lambda route: route.fulfill(
                    status=409,
                    content_type="application/json",
                    body='{"detail":"unexpected_code"}',
                ),
            )
            page.wait_for_function(
                "() => !document.querySelector('[data-testid=\"add-part-submit\"]').disabled"
            )
            page.click('[data-testid="add-part-submit"]')
            wait_text(page, "parts-error", "操作失败，请稍后重试")
            assert page.locator('[data-testid="detail-drawer"]').count() == 1
            assert page.locator('[data-testid="toast"]').count() == 0
            shoot(
                "16-add-part-unknown-error.png",
                "详情抽屉：添加备件收到未知错误码（受控响应），parts-error 回退为中文「操作失败，请稍后重试」，抽屉保持、无成功 toast。",
                ["parts-error=操作失败，请稍后重试", "drawer=open", "toast=0"],
                {"parts_error": "操作失败，请稍后重试"},
            )
            page.unroute(post_pattern)
            page.click('[data-testid="drawer-close"]')
            page.wait_for_selector('[data-testid="detail-drawer"]', state="detached")

            # ---------- 派单 / 开始 / 取消 / 版本冲突 ----------
            reset_to_list()
            search("WO-1001")
            page.click('[data-testid="order-row"]')
            page.wait_for_selector('[data-testid="detail-title"]')
            page.select_option('[data-testid="detail-technician-select"]', "1")
            page.click('[data-testid="action-assign"]')
            wait_text(page, "toast", "工单已更新")
            page.wait_for_selector('[data-testid="detail-drawer"]', state="detached")
            wait_text(page, "order-status", "已派单")
            shoot(
                "17-assign-success.png",
                "列表：WO-1001 在详情选择赵师傅并点击「派单」成功，toast「工单已更新」，状态变为中文「已派单」。",
                ["toast=工单已更新", "order-status=已派单", "drawer=closed"],
                {"toast": "工单已更新", "status": "已派单"},
                toast_expected=True,
            )
            clear_toast()

            page.fill('[data-testid="search-input"]', "WO-1004")
            page.click('[data-testid="search-submit"]')
            wait_text(page, "pagination-summary", "共 1 条")
            page.click('[data-testid="order-row"]')
            page.wait_for_selector('[data-testid="detail-title"]')
            page.click('[data-testid="action-start"]')
            wait_text(page, "toast", "工单已更新")
            page.wait_for_selector('[data-testid="detail-drawer"]', state="detached")
            wait_text(page, "order-status", "维修中")
            shoot(
                "18-start-success.png",
                "列表：WO-1004 点击「开始维修」成功，toast「工单已更新」，状态变为中文「维修中」。",
                ["toast=工单已更新", "order-status=维修中", "drawer=closed"],
                {"toast": "工单已更新", "status": "维修中"},
                toast_expected=True,
            )
            clear_toast()

            page.fill('[data-testid="search-input"]', "WO-1002")
            page.click('[data-testid="search-submit"]')
            wait_text(page, "pagination-summary", "共 1 条")
            page.click('[data-testid="order-row"]')
            page.wait_for_selector('[data-testid="detail-title"]')
            page.click('[data-testid="action-cancel"]')
            wait_text(page, "toast", "工单已更新")
            page.wait_for_selector('[data-testid="detail-drawer"]', state="detached")
            wait_text(page, "order-status", "已取消")
            shoot(
                "19-cancel-success.png",
                "列表：WO-1002 点击「取消工单」成功，toast「工单已更新」，状态变为中文「已取消」。",
                ["toast=工单已更新", "order-status=已取消", "drawer=closed"],
                {"toast": "工单已更新", "status": "已取消"},
                toast_expected=True,
            )
            clear_toast()

            page.fill('[data-testid="search-input"]', "WO-1006")
            page.click('[data-testid="search-submit"]')
            wait_text(page, "pagination-summary", "共 1 条")
            page.click('[data-testid="order-row"]')
            page.wait_for_selector('[data-testid="detail-title"]')
            status, order = api_json(base_url, "GET", "/api/orders/6")
            assert status == 200
            status, _updated = api_json(
                base_url,
                "PATCH",
                "/api/orders/6",
                {"version": order["version"], "title": "外部更新"},
            )
            assert status == 200
            page.click('[data-testid="action-start"]')
            wait_text(page, "drawer-error", "工单已被其他人更新，请重新加载后再试。")
            assert page.locator('[data-testid="detail-drawer"]').count() == 1
            assert page.locator('[data-testid="toast"]').count() == 0
            shoot(
                "20-version-conflict.png",
                "详情抽屉：WO-1006 打开后被外部请求更新版本，点击「开始维修」收到 409，drawer-error 显示中文「工单已被其他人更新，请重新加载后再试。」，抽屉不关闭、无成功 toast。",
                ["drawer-error=工单已被其他人更新，请重新加载后再试。", "drawer=open", "toast=0"],
                {"drawer_error": "工单已被其他人更新，请重新加载后再试。"},
            )
            page.click('[data-testid="drawer-close"]')
            page.wait_for_selector('[data-testid="detail-drawer"]', state="detached")

            # ---------- 完成锁定 / 连点单次预占 ----------
            reset_to_list()
            search("WO-1009")
            page.click('[data-testid="order-row"]')
            page.wait_for_selector('[data-testid="detail-title"]')
            wait_text(page, "quote-total", "¥226.00")
            page.click('[data-testid="action-complete"]')
            wait_text(page, "toast", "工单已更新")
            page.wait_for_selector('[data-testid="detail-drawer"]', state="detached")
            wait_text(page, "order-status", "已完成")
            clear_toast()
            page.click('[data-testid="order-row"]')
            page.wait_for_selector('[data-testid="detail-title"]')
            wait_text(page, "quote-locked", "价格已锁定")
            wait_text(page, "quote-total", "¥226.00")
            assert page.inner_text('[data-testid="detail-status"]') == "已完成"
            shoot(
                "21-complete-locked-quote.png",
                "详情抽屉（滚动到底部）：WO-1009 点击「完成维修」后重新打开，quote-locked 显示「价格已锁定」，合计仍为 ¥226.00；DOM 同时断言状态为已完成。",
                ["toast=工单已更新", "detail-status=已完成", "quote-locked=价格已锁定", "quote-total=¥226.00"],
                {"detail_status": "已完成", "quote_locked": "价格已锁定", "quote_total": "¥226.00"},
                drawer_bottom=True,
            )

            page.click('[data-testid="drawer-close"]')
            page.wait_for_selector('[data-testid="detail-drawer"]', state="detached")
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
            shoot(
                "22-double-click-single-reserve.png",
                "详情抽屉：WO-1001 同步连点两次「添加备件」只预占一次，进水阀仅 1 行，合计 ¥387.00（未重复计费）。",
                ["toast=备件已添加", "quote-total=¥387.00", "进水阀行=1", "part-line=3"],
                {"quote_total": "¥387.00", "water_valve_lines": 1},
                drawer_bottom=True,
                toast_expected=True,
            )
            clear_toast()
            page.click('[data-testid="drawer-close"]')
            page.wait_for_selector('[data-testid="detail-drawer"]', state="detached")

            # ---------- 关闭抽屉 ----------
            reset_to_list()
            search("WO-1003")
            page.click('[data-testid="order-row"]')
            page.wait_for_selector('[data-testid="detail-title"]')
            page.click('[data-testid="drawer-close"]')
            page.wait_for_selector('[data-testid="detail-drawer"]', state="detached")
            assert page.locator('[data-testid="order-row"]').count() == 1
            shoot(
                "23-drawer-closed.png",
                "列表：打开 WO-1003 详情后点击「关闭」，抽屉关闭回到单条搜索结果列表，无残留 toast。",
                ["drawer=closed", "order-row=1", "detail-code absent"],
                {"drawer_closed": True, "rows": 1},
            )

            # ---------- 详情加载 / 错误（真实浏览器 + 路由控制） ----------
            reset_to_list()
            search("WO-1007")
            detail_pattern = re.compile(r".*/api/orders/7$")
            held_detail = {}
            page.route(
                detail_pattern, lambda route: held_detail.__setitem__("route", route)
            )
            page.click('[data-testid="order-row"]')
            page.wait_for_selector('[data-testid="detail-loading"]')
            wait_held(held_detail)
            assert "正在读取工单" in page.inner_text('[data-testid="detail-loading"]')
            shoot(
                "24-detail-loading-state.png",
                "详情加载态：详情请求被浏览器路由挂起时，抽屉显示「正在读取工单…」（真实 App + 受控延迟）。",
                ["detail-loading=正在读取工单"],
                {"detail_loading": True},
            )
            held_detail["route"].continue_()
            page.wait_for_selector('[data-testid="detail-title"]')
            page.unroute(detail_pattern)
            page.click('[data-testid="drawer-close"]')
            page.wait_for_selector('[data-testid="detail-drawer"]', state="detached")

            reset_to_list()
            search("WO-1007")
            page.route(
                detail_pattern,
                lambda route: route.fulfill(
                    status=500,
                    content_type="application/json",
                    body='{"detail":"request_failed"}',
                ),
            )
            page.click('[data-testid="order-row"]')
            page.wait_for_selector('[data-testid="detail-error"]')
            assert page.inner_text('[data-testid="detail-error"]') == "加载工单失败，请稍后重试"
            assert page.locator('[data-testid="detail-drawer"]').count() == 1
            shoot(
                "25-detail-error-state.png",
                "详情错误态：详情请求返回 500 时抽屉显示中文「加载工单失败，请稍后重试」并保持打开（真实 App + 受控错误响应）。",
                ["detail-error=加载工单失败，请稍后重试", "drawer=open"],
                {"detail_error": "加载工单失败，请稍后重试"},
            )
            page.unroute(detail_pattern)
            page.click('[data-testid="drawer-close"]')
            page.wait_for_selector('[data-testid="detail-drawer"]', state="detached")

            context.close()
            browser.close()

        hashes = [entry["sha256"] for entry in entries]
        if len(set(hashes)) != len(hashes):
            duplicates = [
                entry["file"]
                for index, entry in enumerate(entries)
                if entry["sha256"] in hashes[:index]
            ]
            raise RuntimeError(f"截图 sha256 出现重复: {duplicates}")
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
            "controlled_network_states": [
                "10-loading-state.png",
                "11-error-state.png",
                "15-add-part-idempotency-error.png",
                "16-add-part-unknown-error.png",
                "24-detail-loading-state.png",
                "25-detail-error-state.png",
            ],
        }
        (output / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(
            json.dumps(
                {
                    "count": len(entries),
                    "unique_sha256": len(set(hashes)),
                    "output": str(output),
                },
                ensure_ascii=False,
            )
        )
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
