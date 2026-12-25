"""Play the isolated lessons, switch treatment arms and seek in Chrome."""

import os
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

port = int(sys.argv[1]) if len(sys.argv) > 1 else 18765
out = Path(__file__).resolve().parents[1] / "artifacts"
out.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch(
        channel=os.environ.get("BROWSER_CHANNEL", "chrome") or None, headless=True
    )
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda msg: errors.append(msg.text[:180]) if msg.type == "error" else None)
    page.goto(f"http://127.0.0.1:{port}/lessons.html")

    def pick(i):
        page.locator("nav button").nth(i).click()
        expect(page.locator("nav button").nth(i)).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#busy")).to_be_hidden(timeout=25000)

    def seek(n):
        page.locator("#progress").evaluate(
            "(e,v)=>{e.value=v;e.dispatchEvent(new Event('input'))}", n
        )

    def stat(i, text):
        expect(page.locator(".readouts strong").nth(i)).to_have_text(text)

    pick(0)
    page.wait_for_timeout(400)
    page.keyboard.press("Space")
    expect(page.locator("#play")).to_have_text("播放")
    seek(160)
    page.locator("#options button").first.click()
    stat(0, "0.0")
    page.keyboard.press("ArrowRight")
    expect(page.locator("#progress")).to_have_value("161")
    pick(1)
    seek(105)
    stat(0, "6")
    stat(1, "3")
    page.locator("#options button").last.click()
    stat(1, "2")
    page.locator("#options button").first.click()
    stat(1, "6")
    page.click("#reset")
    expect(page.locator("#play")).to_have_text("暂停")
    pick(2)
    seek(135)
    stat(1, "3")
    page.locator("#options button").first.click()
    stat(1, "1")
    page.locator("#options button").last.click()
    stat(3, "0.00")
    seek(9)
    page.click("#style")
    expect(page.locator("#network")).to_be_visible()
    page.screenshot(path=out / "lesson-vision.png", full_page=True)
    page.click("#next")
    expect(page.locator("#state")).to_contain_text("分裂与变异")
    seek(390)
    stat(0, "128")
    stat(1, "7")
    stat(2, "127")
    page.locator("#options button").first.click()
    stat(2, "0")
    stat(3, "0")
    pick(4)
    expect(page.locator("#sample")).to_have_value("4911")
    seek(23)
    page.screenshot(path=out / "lesson-alarm.png", full_page=True)
    seek(60)
    stat(1, "15 / 15")
    page.locator("#options button").first.click()
    stat(1, "12 / 15")
    page.select_option("#sample", "4934")
    expect(page.locator("#busy")).to_be_hidden()
    expect(page.locator("#sample")).to_have_value("4934")
    page.set_viewport_size({"width": 360, "height": 760})
    for i in range(5):
        pick(i)
        seek(20)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), i
    page.screenshot(path=out / "lesson-mobile.png", full_page=True)
    assert not errors, errors
    print("Courses passed: five topics, three arms, seek, pause, stepping and small screen.")
    browser.close()
