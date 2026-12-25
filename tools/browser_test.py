"""End-to-end test. Run against a *dedicated* server and data dir; rewrites slot 1."""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

root = Path(__file__).resolve().parents[1]
out = root / "artifacts"
out.mkdir(exist_ok=True)
port = int(sys.argv[1]) if len(sys.argv) > 1 else 18765
errors = []


def screenshot(tag):
    page.screenshot(path=out / (tag + ".png"))


def wait(js):
    page.wait_for_function(js, timeout=18000)


def checkfit():
    assert page.evaluate("document.body.scrollWidth<=window.innerWidth")
    assert page.evaluate(
        "[...document.querySelectorAll('.page:not([hidden]),header,nav')].every(el=>el.scrollWidth<=el.clientWidth+1)"
    )


def click(q):
    page.locator(q).click(timeout=8000)


def tick():
    return int(page.locator("#tick").inner_text().replace("T ", "").replace(",", ""))


def pause():
    if page.locator("#live").inner_text() != "已暂停":
        click("#play")
    expect(page.locator("#live")).to_have_text("已暂停")


with sync_playwright() as p:
    browser = p.chromium.launch(
        channel=os.environ.get("BROWSER_CHANNEL", "chrome") or None,
        headless=True,
        args=["--enable-unsafe-swiftshader"],
    )
    page = browser.new_page(viewport={"width": 1440, "height": 900}, accept_downloads=True)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text[:260]) if m.type == "error" else None)
    page.goto(f"http://127.0.0.1:{port}")
    page.wait_for_selector("#loading", state="hidden")
    pause()
    click("#create")
    click("#demo")
    expect(page.locator("#live")).to_have_text("演化中")
    pause()
    print("loaded", tick(), flush=True)
    screenshot("browser-home")
    click("#groupsButton")
    expect(page.locator("#groupRows")).to_contain_text("方向一致度")
    assert page.locator("#groupRows span").count() == 24
    screenshot("browser-groups")
    page.keyboard.press("Escape")
    checkfit()
    start = tick()
    click("#step")
    wait(
        "parseInt(document.querySelector('#tick').innerText.slice(2).replaceAll(',',''))==="
        + str(start + 1)
    )
    click("#files")
    click("[data-save=slot1]")
    if page.locator("[data-save=slot1]").inner_text() == "确认覆盖":
        click("[data-save=slot1]")
    expect(page.locator("#dialogBody")).to_contain_text("已保存至")
    click("#dialog [data-close]")
    page.select_option("#speed", "5")
    click("#play")
    expect(page.locator("#live")).to_have_text("演化中")
    page.wait_for_timeout(1500)
    pause()
    assert tick() > start + 10
    click("#rewind")
    expect(page.locator("#live")).to_have_text("回放中")
    expect(page.locator("#create")).to_be_disabled()
    click("#replayPlay")
    page.wait_for_timeout(320)
    click("#now")
    expect(page.locator("#live")).to_have_text("已暂停")
    click("#files")
    click("[data-load=slot1]")
    wait(
        "parseInt(document.querySelector('#tick').innerText.slice(2).replaceAll(',',''))==="
        + str(start + 1)
    )
    print("passed pause / step / replay / restore", flush=True)
    click("[data-tab=details]")
    click("#pickRed")
    page.wait_for_selector("#specimen", state="visible")
    expect(page.locator("#agentName")).to_contain_text("消费者")
    click("#brainLarge")
    page.wait_for_selector("#largeBrain", state="visible")
    page.wait_for_timeout(300)
    screenshot("browser-brain")
    page.keyboard.press("Escape")
    with page.expect_download() as download:
        click("#exportGene")
    download.value.save_as(out / "gene.json")
    doc = json.loads((out / "gene.json").read_text())
    assert doc["kind"] == 1 and len(doc["dna"]) == 300
    click("[data-tab=settings]")
    page.set_input_files("#geneFile", out / "gene.json")
    expect(page.locator("#toast")).to_contain_text("基因已导入")
    page.wait_for_timeout(500)
    print("passed genome export/import", flush=True)
    click("#deselect")
    click("#fit")
    page.wait_for_timeout(180)
    screenshot("browser-full")
    click("#fit")
    page.keyboard.press("f")
    expect(page.locator("#filmchart")).to_be_visible()
    page.wait_for_timeout(500)
    screenshot("browser-film")
    page.keyboard.press("l")
    wait("document.body.classList.contains('film')&&document.body.classList.contains('lapse')")
    page.wait_for_timeout(230)
    screenshot("browser-lapse")
    expect(page.locator("#speed")).to_have_value("15")
    page.keyboard.press("f")
    click("[data-tab=overview]")
    with page.expect_download() as csv:
        click("#csv")
    csv.value.save_as(out / "ui.csv")
    assert "meanLinks" in (out / "ui.csv").read_text(encoding="utf-8-sig")
    click("#create")
    click("#crisis")
    expect(page.locator("#seed")).to_have_text("SEED 10")
    pause()
    assert tick() >= 750 * 60
    click("#create")
    expect(page.locator("#nGreen")).to_be_disabled()
    seed1 = page.input_value("#nSeed")
    page.select_option("#profile", "trace")
    expect(page.locator("#presetInfo")).to_contain_text("随机子流")
    assert not page.locator("#nRescue").is_checked()
    click("#newForm button[type=submit]")
    expect(page.locator("#scene")).to_have_text("轨迹校准", timeout=15000)
    pause()
    click("#create")
    page.select_option("#profile", "cycles")
    assert page.input_value("#nSeed") != seed1
    page.select_option("#profile", "outcome")
    assert page.input_value("#nSeed") == seed1
    page.click("#limits summary")
    expect(page.locator("#capGreen")).to_have_value("750")
    expect(page.locator("#capRed")).to_have_value("150")
    page.fill("#capRed", "1")
    click("#newForm button[type=submit]")
    expect(page.locator("#presetInfo")).to_contain_text("容量至少")
    page.fill("#capRed", "80")
    expect(page.locator("#nGreen")).to_have_value("250")
    expect(page.locator("#nRed")).to_have_value("17")
    assert not page.locator("#nRescue").is_checked()
    click("#newForm button[type=submit]")
    expect(page.locator("#scene")).to_have_text("视频开局", timeout=15000)
    pause()
    click("#help")
    expect(page.locator("#dialogBody")).to_contain_text("消费者 80")
    page.keyboard.press("Escape")
    assert tick() < 1000
    page.keyboard.press("l")
    expect(page.locator("#speed")).to_have_value("15")
    page.keyboard.press("Escape")
    expect(page.locator("#speed")).to_have_value("1")
    click("#create")
    click("[data-mode=classic]")
    expect(page.locator("#nGreen")).to_be_enabled()
    click("[data-mode=eco]")
    page.fill("#nGreen", "160")
    page.fill("#nRed", "20")
    page.select_option("#nDevice", "cpu")
    click("#newForm button[type=submit]")
    expect(page.locator("#scene")).to_have_text("扩展生态", timeout=12000)
    pause()
    click("[data-tab=settings]")
    click("#signals")
    expect(page.locator("#signals")).not_to_be_checked()
    click("#rescue")
    expect(page.locator("#rescue")).to_be_checked()
    page.locator("#light").focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Tab")
    page.wait_for_timeout(500)
    print("light", page.locator("#light").input_value(), flush=True)
    assert float(page.locator("#light").input_value()) > 1
    click("#defaults")
    page.wait_for_timeout(500)
    assert float(page.locator("#light").input_value()) == 1
    click("#addGreen")
    page.wait_for_selector("#specimen", state="visible")
    expect(page.locator("#senses")).to_be_hidden()
    click("[data-tab=settings]")
    click("#signals")
    expect(page.locator("#sender")).to_be_visible()
    page.select_option("#sender", "green")
    page.wait_for_timeout(250)
    expect(page.locator("#sender")).to_have_value("green")
    click("[data-tab=details]")
    expect(page.locator("#senses")).to_be_visible()
    for width, height in [(1366, 768), (810, 800), (390, 844), (360, 750)]:
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_timeout(230)
        checkfit()
        screenshot("browser-" + str(width))
    click("#create")
    assert page.evaluate(
        "document.querySelector('#newDialog').scrollWidth<=document.querySelector('#newDialog').clientWidth+1"
    )
    screenshot("browser-create-mobile")
    page.keyboard.press("Escape")
    print("passed controls, settings, CSV, CPU world, responsive UI", flush=True)
    browser.close()
    assert not errors, errors
    print("E2E passed", flush=True)
