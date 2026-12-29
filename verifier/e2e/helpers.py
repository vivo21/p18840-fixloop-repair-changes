from __future__ import annotations

import json
import urllib.request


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


def api_json(base_url: str, method: str, path: str, payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        base_url + path,
        data=data,
        method=method,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "fixloop-e2e/1.0",
        },
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        body = response.read().decode("utf-8")
        return response.status, json.loads(body) if body else None
