"""Exercise a 900 s experiment in Chrome. Use an isolated verification server."""

import csv
import json
import os
import statistics
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = Path(__file__).resolve().parents[1]
url = f"http://127.0.0.1:{int(sys.argv[1])}"
errors = []


def measure(filename):
    """Independent check of both renderers, using the stdlib and the raw tables."""
    cfg = json.loads((BASE / "genesis/video.json").read_text("utf8"))["trace"]
    with (BASE / "reports/trace.csv").open(encoding="utf-8-sig") as f:
        series = list(csv.DictReader(f))
    with (BASE / "reports" / filename).open(encoding="utf-8-sig") as f:
        ref = list(csv.DictReader(f))
    result = [None] * 4
    for j, color in enumerate(("green", "red")):
        measured = [
            int(series[round(float(row["tick"]) / 60)][color]) / cfg["cap_" + color] for row in ref
        ]
        estimate = [float(row[color + "Fraction"]) for row in ref]
        error = statistics.mean(abs(v - w) for v, w in zip(measured, estimate))
        result[j] = f"{100 * error:.1f}"
        result[j + 2] = f"{statistics.correlation(measured, estimate):.3f}"
    return result


held = measure("interleaved.csv")
training = measure("reference-curve.csv")
print("MAE and correlations, held / used:", held, training, flush=True)
with sync_playwright() as p:
    browser = p.chromium.launch(
        channel=os.getenv("BROWSER_CHANNEL", "chrome") or None,
        headless=True,
        args=["--enable-unsafe-swiftshader"],
    )
    page = browser.new_page(viewport={"width": 1440, "height": 930})
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("response", lambda res: errors.append(res.url) if res.status >= 400 else None)
    page.goto(url + "/reports/alignment.html")
    for profile in ["cycles", "outcome", "trace"]:
        page.click(f"[data-key={profile}]")
        expect(page.locator("#openSample a")).to_have_attribute("href", "/#video-" + profile)
    current = page.request.get(url + "/api/populations").json()["run"]
    page.click("#openSample a")
    expect(page.locator("#newDialog")).to_be_visible(timeout=30000)
    expect(page.locator("#profile")).to_have_value("trace")
    assert page.request.get(url + "/api/populations").json()["run"] == current
    page.select_option("#nDevice", "cpu")
    page.click("#newForm button[type=submit]")
    expect(page.locator("#scene")).to_have_text("轨迹校准", timeout=30000)
    page.click("#compareRun")
    expect(page.locator("#runCompare")).to_be_visible()
    page.click("#matchPlay")
    expect(page.locator("#live")).to_have_text("已暂停")
    expect(page.locator("#matchPlay")).to_have_text("继续演化")
    page.click("#matchPlay")
    expect(page.locator("#live")).to_have_text("演化中")
    assert page.request.post(url + "/api", data={"cmd": "speed", "value": 1000}).ok
    print("Running trace at maximum speed", flush=True)
    expect(page.locator("#matchCount")).to_contain_text("15:00 · 已对照 60 / 60", timeout=240000)
    page.click("#matchPlay")
    expect(page.locator("#live")).to_have_text("已暂停")
    for key, value in zip(["mae0", "mae1", "corr0", "corr1"], held):
        expect(page.locator("#" + key)).to_have_text(value)
    table = page.request.get(url + "/api/populations").json()
    with (BASE / "reports/trace.csv").open(encoding="utf-8-sig") as f:
        recorded = [[int(row[k]) for k in ["step", "green", "red"]] for row in csv.DictReader(f)]
    assert table["rows"] == recorded
    print("All", len(recorded), "live rows match the recording.", flush=True)
    page.locator("#readingIndex").focus()
    page.keyboard.press("Home")
    expect(page.locator("#matchTime")).to_have_text("00:16")
    page.locator("#matchPlot0").click(position={"x": 355, "y": 60})
    expect(page.locator("#matchTime")).not_to_have_text("00:16")
    page.click("#followReading")
    expect(page.locator("#followReading")).to_be_disabled()
    page.screenshot(path=BASE / "artifacts/compare-live.jpg", quality=91)
    page.select_option("#pointSet", "0")
    expect(page.locator("#matchCount")).to_contain_text("62 / 62")
    for key, value in zip(["mae0", "mae1", "corr0", "corr1"], training):
        expect(page.locator("#" + key)).to_have_text(value)
    page.reload()
    page.wait_for_selector("#loading", state="hidden")
    expect(page.locator("#newDialog")).not_to_be_visible()
    page.click("#compareRun")
    expect(page.locator("#matchCount")).to_contain_text("60 / 60")
    expect(page.locator("#corr0")).to_have_text(held[2])
    page.set_viewport_size({"width": 360, "height": 780})
    page.wait_for_timeout(400)
    assert page.locator("#dialog").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
    page.screenshot(path=BASE / "artifacts/compare-mobile.jpg", quality=91)
    page.keyboard.press("Escape")
    assert not errors, errors
    browser.close()
    print("Both sets of live statistics and mobile reload passed.")
