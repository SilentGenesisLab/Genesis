import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np
import pytest

from genesis import __main__ as cli
from genesis.model import Config
from genesis.storage import load, save, snapshot
from genesis.world import World


def test_intermediate_restart(tmp_path):
    w = World(Config(green=30, red=5, backend="cpu", start="random", seed=2026))
    w.run(137)
    resume = tmp_path / "input.npz"
    save(resume, snapshot(w))
    out = tmp_path / "new"
    args = argparse.Namespace(load=resume, backend=None, output=out, seconds=7)
    cli.experiment(args, Config())
    w.run(7 * 60)
    other = load(out / "world.npz")
    assert other.cfg.backend == "cpu" and other.clock == w.clock
    assert np.array_equal(other.s[: w.n], w.s[: w.n])
    assert json.loads((out / "report.json").read_text())["seconds"] == 7


@pytest.mark.parametrize("profile", ["outcome", "cycles", "trace"])
def test_video_cli(profile, monkeypatch, tmp_path):
    monkeypatch.setattr(
        sys,
        "argv",
        ["genesis", "--headless", "--video", profile, "--seconds", "6", "--output", str(tmp_path)],
    )
    cli.main()
    data = (
        Path(__file__).resolve().parents[1]
        / "reports"
        / ("video.csv" if profile == "outcome" else profile + ".csv")
    )
    with (tmp_path / "series.csv").open() as inp, data.open(encoding="utf-8-sig") as ref:
        actual = list(csv.DictReader(inp))
        expected = list(csv.DictReader(ref))
    assert actual == expected[:7]
    assert load(tmp_path / "world.npz").cfg.profile == profile


def test_capacity_cli(monkeypatch, tmp_path):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "genesis",
            "--headless",
            "--video",
            "cycles",
            "--seed",
            "0",
            "--cap-red",
            "50",
            "--seconds",
            "0",
            "--output",
            str(tmp_path),
        ],
    )
    cli.main()
    w = load(tmp_path / "world.npz")
    assert w.limits == (750, 50) and w.clock == 0 and w.cfg.seed == 0
