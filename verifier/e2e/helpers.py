from __future__ import annotations


def wait_text(page, testid: str, text: str, timeout: int = 15000):
    page.wait_for_function(
        "(args) => { const el = document.querySelector('[data-testid=\"' + args.testid + '\"]'); "
        "return !!el && el.textContent.includes(args.text); }",
        arg={"testid": testid, "text": text},
        timeout=timeout,
    )


def open_order(page, base_url: str, code: str):
    page.goto(base_url, wait_until="domcontentloaded")
    page.wait_for_selector('[data-testid="order-row"]')
    page.fill('[data-testid="search-input"]', code)
    page.click('[data-testid="search-submit"]')
    wait_text(page, "pagination-summary", "共 1 条")
    page.click('[data-testid="order-row"]')
    page.wait_for_selector('[data-testid="detail-title"]')
