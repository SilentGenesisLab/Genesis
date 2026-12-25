"""Read the offline experiment and alignment reports in a real browser."""

import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = Path(__file__).resolve().parents[1]
errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(
        channel=os.environ.get("BROWSER_CHANNEL", "chrome") or None, headless=True
    )
    page = browser.new_page(viewport={"width": 1380, "height": 860})
    page.on("pageerror", lambda e: errors.append(str(e)))
    for file in ("experiments", "alignment"):
        page.goto((BASE / "reports" / (file + ".html")).as_uri())
        if file == "experiments":
            expect(page.locator("#seeds button")).to_have_count(12)
            expect(page.locator("#red")).to_have_text("0")
            page.locator("#seeds [data-seed='7']").click()
            expect(page.locator("#green")).to_have_text("0")
            page.locator("tbody tr[data-seed='314']").click()
            expect(page.locator("#time")).to_have_text("16:00")
            expect(page.locator("#contests tr")).to_have_count(5)
            expect(page.locator("#endurance tr")).to_have_count(8)
            page.locator("#contests tr").last.click()
            expect(page.locator("#deltas")).to_contain_text("(-16)")
            page.select_option("#signalSeed", "73")
            expect(page.locator("#channels tr").last).to_contain_text("230.0")
            expect(page.locator("#alarm tr")).to_have_count(3)
            expect(page.locator("#alarm tr").last).to_contain_text("1667.42")
            page.select_option("#alarmSeed", "4911")
            expect(page.locator("#alarm tr").last).to_contain_text("1691.35")
            page.evaluate("scrollTo(0,0)")
        else:
            expect(page.locator("svg polyline")).to_have_count(4)
            expect(page.locator("#description")).to_contain_text("校准样本")
            page.click("button[data-points=holdout]")
            expect(page.locator("#description")).to_contain_text("60 个观测点")
            expect(page.locator("#control")).to_have_attribute("max", "59")
            page.click("button[data-points=ref]")
            page.click("button[data-key=outcome]")
            before = page.locator("#description").inner_text()
            page.click("button[data-key=cycles]")
            assert before != page.locator("#description").inner_text()
            page.click("button[data-key=outcome]")
            assert before == page.locator("#description").inner_text()
            page.locator("#control").focus()
            page.keyboard.press("End")
            expect(page.locator("#at")).to_have_text("14:24")
            page.keyboard.press("Home")
            expect(page.locator("#at")).to_have_text("00:01")
            page.locator("#g1").hover(position={"x": 358, "y": 77})
            assert page.locator("#at").inner_text() != "00:01"
        print(file, page.locator("h1").inner_text(), flush=True)
        assert page.evaluate("[...document.links].filter(l=>l.protocol==='file:').length>3")
        for link in page.locator("a").all():
            path = link.get_attribute("href")
            if not path.startswith("http"):
                assert (BASE / "reports" / path).exists(), path
        page.screenshot(path=BASE / "artifacts" / (file + "-report.png"), full_page=True)
        page.set_viewport_size({"width": 375, "height": 844})
        assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
        page.set_viewport_size({"width": 1380, "height": 860})
    browser.close()
    assert not errors, errors
    print("Offline reports passed")
