from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from helpers import open_order, wait_text  # noqa: E402


def test_ui_dashboard_loads(page, base_url):
    page.goto(base_url, wait_until="domcontentloaded")
    page.wait_for_selector('[data-testid="order-row"]')
    assert page.inner_text('[data-testid="summary-total"]') == "16"
    assert page.locator('[data-testid="order-row"]').count() == 8
    assert page.locator('[data-testid="sla-filter"]').count() == 1
    sla_labels = page.locator('[data-testid="order-sla"]').all_inner_texts()
    assert sla_labels
    assert all(label in {"正常", "已超时", "已达成", "已取消"} for label in sla_labels)
    assert page._errors == []  # type: ignore[attr-defined]


def test_ui_sla_filter_pagination_and_search(page, base_url):
    page.goto(base_url, wait_until="domcontentloaded")
    page.wait_for_selector('[data-testid="order-row"]')
    page.select_option('[data-testid="sla-filter"]', "breached")
    wait_text(page, "pagination-summary", "共 12 条")
    assert page.locator('[data-testid="order-row"]').count() == 8
    assert page.locator('[data-testid="order-sla"]').all_inner_texts() == ["已超时"] * 8

    page.click('[data-testid="page-next"]')
    wait_text(page, "pagination-summary", "第 2 / 2 页")
    assert page.input_value('[data-testid="sla-filter"]') == "breached"
    assert page.locator('[data-testid="order-row"]').count() == 4

    page.fill('[data-testid="search-input"]', "空调")
    page.click('[data-testid="search-submit"]')
    wait_text(page, "pagination-summary", "共 3 条")
    assert page.input_value('[data-testid="sla-filter"]') == "breached"
    assert page.locator('[data-testid="order-row"]').count() == 3
    assert page.locator('[data-testid="order-status"]').all_inner_texts() == [
        "待处理",
        "待处理",
        "已完成",
    ]


def test_ui_drawer_quote_and_add_part(page, base_url):
    open_order(page, base_url, "WO-1007")
    wait_text(page, "quote-total", "¥578.05")
    assert page.inner_text('[data-testid="quote-parts"]') == "¥427.00"
    assert page.inner_text('[data-testid="quote-labor"]') == "¥159.00"
    assert page.inner_text('[data-testid="quote-member-discount"]') == "¥7.95"
    assert page.inner_text('[data-testid="quote-coupon"]') == "¥0.00"
    assert page.inner_text('[data-testid="detail-sla-state"]') == "已超时"
    assert page.inner_text('[data-testid="quote-locked"]') == ""
    assert page.locator('[data-testid="part-line"]').count() == 2

    page.select_option('[data-testid="add-part-select"]', "1")
    page.fill('[data-testid="add-part-qty"]', "1")
    page.click('[data-testid="add-part-submit"]')
    wait_text(page, "toast", "备件已添加")
    wait_text(page, "quote-total", "¥616.05")
    assert page.inner_text('[data-testid="quote-parts"]') == "¥465.00"
    assert page.locator('[data-testid="part-line"]').count() == 3
    assert page.locator('[data-testid="parts-error"]').inner_text() == ""


def test_ui_insufficient_stock_keeps_drawer_open(page, base_url):
    open_order(page, base_url, "WO-1001")
    wait_text(page, "quote-total", "¥344.00")
    page.select_option('[data-testid="add-part-select"]', "7")
    page.fill('[data-testid="add-part-qty"]', "3")
    page.click('[data-testid="add-part-submit"]')
    wait_text(page, "parts-error", "库存不足，请调整数量")
    assert page.locator('[data-testid="detail-drawer"]').count() == 1
    assert page.locator('[data-testid="toast"]').count() == 0
    assert page.inner_text('[data-testid="quote-total"]') == "¥344.00"


def test_ui_complete_locks_quote(page, base_url):
    open_order(page, base_url, "WO-1009")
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


def test_ui_double_click_reserves_once(page, base_url):
    open_order(page, base_url, "WO-1001")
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
    assert page.locator('[data-testid="part-line"]').count() == 3
    names = page.locator('[data-testid="part-line"]').all_inner_texts()
    assert sum("进水阀" in name for name in names) == 1
