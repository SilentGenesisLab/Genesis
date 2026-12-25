"""Exercise Canvas 2D without WebGL, plus a paused reconnect in Chrome."""

import os
import re
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

port = int(sys.argv[1])
out = Path(__file__).resolve().parents[1] / "artifacts"
errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(
        channel=os.environ.get("BROWSER_CHANNEL", "chrome") or None,
        headless=True,
        args=["--disable-webgl"],
    )
    page = browser.new_page(viewport={"width": 1260, "height": 800})
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{port}/")
    page.wait_for_selector("#loading", state="hidden")
    expect(page.locator("#perf")).to_have_attribute("title", re.compile("Canvas"))
    pixels = page.evaluate("""()=>{
    const c=document.getElementById('world')
    return c.getContext('2d').getImageData(0,0,c.width,c.height).data.filter((v,i)=>i%4===3&&v>0).length
    }""")
    assert pixels > 100
    page.click("[data-tab=details]")
    page.click("#pickRed")
    expect(page.locator("#agentName")).to_contain_text("消费者")
    page.screenshot(path=out / "fallback.png")
    page.reload()
    page.wait_for_selector("#loading", state="hidden")
    expect(page.locator("#total")).not_to_have_text("—")
    assert not errors, errors
    print("Canvas 2D painted", pixels, "pixels and reconnected")
    browser.close()
