"""Check a 100k world in a real browser. Only point this at a dedicated test server."""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

port = int(sys.argv[1])
out = Path(__file__).resolve().parents[1] / "artifacts"
out.mkdir(exist_ok=True)
errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(
        channel=os.environ.get("BROWSER_CHANNEL", "chrome") or None,
        headless=True,
        args=["--enable-unsafe-swiftshader"],
    )
    page = browser.new_page(viewport={"width": 1360, "height": 850})
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text[:240]) if m.type == "error" else None)
    page.goto(f"http://127.0.0.1:{port}")
    page.wait_for_selector("#loading", state="hidden")

    def api(cmd, **kw):
        r = page.request.post(
            f"http://127.0.0.1:{port}/api", data={"cmd": cmd, **kw}, timeout=65000
        )
        assert r.ok, r.text()
        return r.json()

    def read(field):
        return int(page.locator("#" + field).inner_text().replace("T ", "").replace(",", ""))

    try:
        api(
            "new",
            config={
                "green": 90909,
                "red": 9091,
                "start": "adapted",
                "seed": 6909,
                "backend": "cuda",
            },
        )
        expect(page.locator("#seed")).to_have_text("SEED 6909", timeout=60000)
        page.wait_for_function(
            "parseInt(document.querySelector('#tick').innerText.slice(2).replaceAll(',',''))>60",
            timeout=60000,
        )
        api("pause", value=True)
        expect(page.locator("#live")).to_have_text("已暂停")
        page.wait_for_timeout(300)
        tick = read("tick")
        n = read("total")
        assert n > 90000 and n == read("green") + read("red")
        page.click("#fit")
        page.wait_for_timeout(450)
        page.screenshot(path=out / "browser-scale.png")
        page.click('[data-tab="details"]')
        page.click("#pickRed")
        expect(page.locator("#agentName")).to_contain_text("消费者")
        page.click("#step")
        expect(page.locator("#tick")).to_have_text("T " + format(tick + 1, ","), timeout=10000)
        result = {
            "requested": 100000,
            "actual": n,
            "step": tick,
            "engine": page.locator("#perf").get_attribute("title"),
            "individual": page.locator("#agentName").inner_text(),
            "errors": errors,
        }
        print(result, flush=True)
        assert not errors
        (out / "browser-scale.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), "utf8"
        )
    finally:
        api("demo")
        api("pause", value=True)
        browser.close()
