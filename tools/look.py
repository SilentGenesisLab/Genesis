import sys
from pathlib import Path

from playwright.sync_api import TimeoutError as BrowserTimeout
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
(root / "artifacts").mkdir(exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch(
        channel="chrome", headless=True, args=["--enable-unsafe-swiftshader"]
    )
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.on("pageerror", lambda e: print("ERROR", e, flush=True))
    page.on(
        "console",
        lambda m: (
            print("console", m.text[:220], flush=True) if m.type in ["warning", "error"] else None
        ),
    )
    page.goto("http://127.0.0.1:" + (sys.argv[1] if len(sys.argv) > 1 else "18765"))

    def shot(name):
        page.wait_for_timeout(425)
        page.screenshot(path=root / "artifacts" / (name + ".png"))

    try:
        page.wait_for_selector("#loading", state="hidden", timeout=6500)
    except BrowserTimeout:
        print("loading timed out")
    shot("overview")
    print(page.locator("body").inner_text()[:500])
    page.click('[data-tab="details"]', timeout=2000)
    page.click("#pickRed")
    shot("individual")
    page.keyboard.press("f")
    shot("film")
    page.keyboard.press("f")
    page.click("#create")
    shot("configure")
    page.keyboard.press("Escape")
    page.set_viewport_size({"width": 390, "height": 844})
    shot("mobile")
    browser.close()
