"""Verify local, time-aligned playback without altering the live simulation."""

import os
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

port = int(sys.argv[1]) if len(sys.argv) > 1 else 18765
root = Path(__file__).resolve().parents[1]
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        channel=os.getenv("BROWSER_CHANNEL", "chrome") or None, headless=True
    )
    page = browser.new_page(viewport={"width": 1440, "height": 930})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)
    base = f"http://127.0.0.1:{port}"
    page.goto(base + "/reports/alignment.html")
    items = page.request.get(base + "/api/clips").json()
    assert "reference" in items and "outcome" in items and "cycles" in items
    for key in ("outcome", "cycles", "trace"):
        if key not in items:
            continue
        page.click("button[data-key=" + key + "]")
        page.wait_for_function(
            "key=>simClip.src.endsWith(key)&&!simClip.seeking&&simClip.readyState>=2&&refClip.readyState>=2",
            arg=key,
            timeout=30000,
        )
        expect(page.locator("#movies")).to_be_visible()
        assert page.evaluate(
            "simClip.videoWidth===1440&&refClip.videoHeight===720&&Math.abs(refClip.videoWidth-1108)<=2"
        )
        page.locator("#movieSeek").evaluate(
            "(e)=>{e.value=450;e.dispatchEvent(new Event('input'))}"
        )
        page.wait_for_function(
            "!refClip.seeking&&!simClip.seeking&&Math.abs(refClip.currentTime-mapping(450)[0])<.02&&Math.abs(simClip.currentTime-30)<.01"
        )
        expect(page.locator("#movieTime")).to_have_text("07:30")
        ref = page.evaluate("refClip.currentTime")
        assert 651 < ref < 653, ref
        page.select_option("#movieRate", ".5")
        page.click("#moviePlay")
        expect(page.locator("#moviePlay")).to_have_text("暂停", timeout=15000)
        page.wait_for_function(
            "simClip.currentTime>30.35&&refClip.currentTime>" + str(ref + 0.2), timeout=25000
        )
        page.click("#moviePlay")
        expect(page.locator("#moviePlay")).to_have_text("播放")
        assert page.evaluate("refClip.paused&&simClip.paused")
        page.locator("#control").focus()
        page.keyboard.press("End")
        page.wait_for_function("!refClip.seeking&&!simClip.seeking&&simClip.currentTime>57.5")
        assert abs(page.evaluate("refClip.currentTime") - 20429 / 30) < 0.08
        page.locator("#movieSeek").evaluate(
            "(e)=>{e.value=260;e.dispatchEvent(new Event('input'))}"
        )
        page.wait_for_function("!refClip.seeking&&!simClip.seeking&&simClip.currentTime<18")
        page.evaluate("scrollTo(0,0)")
        page.wait_for_timeout(220)
        page.screenshot(path=root / "artifacts" / ("watch-" + key + ".jpg"), quality=88)
        print(key, "synchronized at 450s to", round(ref, 4), "s of reference video", flush=True)
    page.set_viewport_size({"width": 375, "height": 800})
    assert page.evaluate("document.body.scrollWidth<=innerWidth")
    assert not errors, errors
    browser.close()
