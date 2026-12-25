"""Quantitative integrity checks for the reproducible release tables."""

import csv
import json
from collections import defaultdict
from pathlib import Path

import pytest

from genesis.presets import PROFILES

ROOT = Path(__file__).resolve().parents[1] / "reports"


def rows(name):
    with (ROOT / name).open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


@pytest.mark.parametrize("profile", ["outcome", "cycles", "trace"])
def test_trial_accounting(profile):
    cfg = PROFILES[profile]
    data = rows("video.csv" if profile == "outcome" else profile + ".csv")
    assert len(data) == 901 and all(int(row["step"]) == 60 * i for i, row in enumerate(data))
    assert bool(cfg.substreams) == (profile == "trace")
    for row in data:
        assert int(row["rescues"]) == 0
        assert int(row["births"]) == int(row["greenDivisions"]) + int(row["redDivisions"])
        assert int(row["fed"]) <= int(row["kills"]) <= int(row["deaths"])
        assert 0 <= int(row["green"]) <= cfg.cap_green
        assert 0 <= int(row["red"]) <= cfg.cap_red
        assert int(row["green"]) + int(row["red"]) == cfg.green + cfg.red + int(
            row["births"]
        ) - int(row["deaths"])
    for k in ("births", "deaths", "kills", "fed", "generation"):
        vals = [int(row[k]) for row in data]
        assert vals == sorted(vals)
    if profile == "trace":
        chosen = json.loads((ROOT / "conditioned.json").read_text("utf8"))
        assert chosen["series"] == [[int(r["green"]), int(r["red"])] for r in data]
        assert len(rows("sampling.csv")) == chosen["total"]
        assert chosen["extinction"] == next(i for i, r in enumerate(data) if r["red"] == "0")
        assert (chosen["eventTick"] + 59) // 60 == chosen["extinction"]
        assert int(data[-1]["green"]) > 0


def test_distinct_measurements():
    first, other = rows("reference-curve.csv"), rows("interleaved.csv")
    selected = {r["videoFrame"] for r in first}
    extra = {r["videoFrame"] for r in other}
    assert len(selected) == 62 and len(extra) == 60 and selected.isdisjoint(extra)
    assert len(rows("fit.csv")) == 352
    for data in (first, other):
        assert all(0 <= float(r[k]) <= 1 for k in ("greenFraction", "redFraction") for r in data)


def test_endurance_and_interventions():
    table = defaultdict(list)
    for r in rows("endurance.csv"):
        assert r["rescues"] == "0"
        table[int(r["seed"]), int(r["capRed"])].append(r)
    summary = json.loads((ROOT / "endurance.json").read_text("utf8"))
    assert len(table) == len(summary) == 8
    for result in summary:
        cfg = result["cfg"]
        data = table[cfg["seed"], cfg["cap_red"]]
        assert [int(r["second"]) for r in data] == list(range(result["seconds"] + 1))
        assert [int(data[-1][k]) for k in ("green", "red")] == result["final"]
        assert [min(int(r[k]) for r in data) for k in ("green", "red")] == result["low"]
        assert result["added"] == result["rescues"] == 0
    assert sum(min(r["low"]) > 0 and r["seconds"] == 3600 for r in summary) == 2
    assisted = rows("soak-series.csv")
    assert len(assisted) == 3601 and assisted[-1]["rescues"] == "1"


def test_matched_alarm_trials():
    records = rows("alarm.csv")
    assert len(records) == 24 * 3
    seeds = defaultdict(dict)
    for row in records:
        assert int(row["kills"]) + int(row["green"]) == 18
        seeds[int(row["seed"])][row["condition"]] = row
    assert set(seeds) == set(range(4911, 4935))
    assert all(set(r) == {"constant", "muted", "signal"} for r in seeds.values())
    assert all(
        float(r["signal"]["teamEnergy"]) > float(r["constant"]["teamEnergy"])
        for r in seeds.values()
    )


def test_reference_visibility_thresholds():
    table = rows("end-frames.csv")
    assert [int(r["frame"]) for r in table] == list(range(20390, 20465))
    assert [
        max(int(r["frame"]) for r in table if int(r[key])) for key in ("red25", "red32", "red42")
    ] == [20429, 20428, 20427]
    for r in table:
        assert int(r["red25"]) >= 0 and int(r["red25Area6"]) >= 0
        if int(r["frame"]) >= 20430:
            assert int(r["green25"]) > 0 and int(r["red25"]) == 0
    assert int(table[20430 - 20390]["visibleTicks"]) == 51864
    assert any(int(r["red25Area6"]) > 0 for r in table if int(r["frame"]) >= 20430)


def test_old_calibration_remains_replayable():
    old = json.loads((ROOT / "first-trace.json").read_text("utf8"))
    table = rows("first-trace.csv")
    assert len(table) == 901
    assert [[int(r["green"]), int(r["red"])] for r in table] == old["series"]
    assert old["eventTick"] == 52325 and old["total"] == 5424
    assert len(old["particles"][0]["substreams"]) == 23
