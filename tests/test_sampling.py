"""Regression checks for optional branching in the offline sampler."""

from dataclasses import replace

import numpy as np
import pytest

from genesis.lessons import lesson
from genesis.model import Config
from genesis.storage import load, save, snapshot
from genesis.world import STREAM_BLOCK, World
from tools.fit_video import ScreeningWorld


def test_lesson_energy_and_brains():
    off, normal = [lesson("energy", level)["frames"] for level in (0, 1)]
    assert off[-1]["energy"] == off[-1]["speed"] == 0
    assert any(f["rest"] for f in normal) and normal[-1]["active"]
    straight, turn, drive = [lesson("vision", level)["frames"] for level in range(3)]
    assert [frames[-1]["kills"] for frames in (straight, turn, drive)] == [1, 3, 3]
    assert straight[0]["nodes"][48] == 0 and turn[0]["nodes"][48] > 0
    assert turn[-1]["speed"] > 20 and drive[-1]["speed"] == 0
    static, evolving = [lesson("heritage", level)["frames"][-1] for level in (0, 1)]
    assert static["linked"] == static["active"] == 0
    assert evolving["linked"] > 100 and evolving["active"] > 60
    assert static["gen"] == evolving["gen"] == 7


def test_branching_purely_random_replay_from_initial_conditions(tmp_path):
    base = Config(seed=230, green=80, red=5, cap_green=270, backend="cpu", fertility=2)
    cfg = replace(base, substreams=[(1, 29728), (2, 3015)])
    natural = World(base)
    sample = World(cfg)
    while sample.births < STREAM_BLOCK:
        assert natural.births == sample.births
        assert natural.rng.bit_generator.state == sample.rng.bit_generator.state
        natural.step()
        sample.step()
        assert sample.clock < 3600
    assert natural.rng.bit_generator.state != sample.rng.bit_generator.state
    path = tmp_path / "at-branch.npz"
    save(path, snapshot(sample))
    copy = load(path)
    assert copy.cfg == sample.cfg
    copy.run(1290)
    sample.run(1290)
    assert sample.births >= 128
    assert copy.rng.bit_generator.state == sample.rng.bit_generator.state
    assert np.array_equal(copy.s, sample.s)
    screen = ScreeningWorld(cfg).run(copy.clock)
    assert list(screen.history) == list(copy.history)
    assert copy.rescues == copy.added == 0


@pytest.mark.parametrize(
    "value", [1, ["bad"], [[-1, 1]], [[1, -5]], [[2, 7], [2, 5]], [[1, 2**32]], [[1, True]]]
)
def test_substream_validation(value):
    with pytest.raises(ValueError):
        Config(substreams=value)


def test_alarm_genomes_are_matched_on_position_and_isolate_send():
    from genesis.alarm import play
    from genesis.model import SA

    silent, fitted, active = [play(4911, i) for i in range(3)]
    assert np.array_equal(silent.s, fitted.s) and np.array_equal(silent.s, active.s)
    assert np.array_equal(silent.g, active.g)
    assert not np.array_equal(silent.g, fitted.g)
    for w in (silent, active):
        w.run(4)
    assert np.array_equal(silent.s[:, :2], active.s[:, :2])
    assert np.all(silent.s[:, SA] == 0)
    assert np.count_nonzero(active.s[:, SA]) == 3
    frames = lesson("alarm", 2, 4911)["frames"]
    assert frames[-1]["receivers"] == 15 and frames[-1]["green"] == 17
    assert any(x > 0.8 for frame in frames for _, x in frame["senders"])
    assert lesson("alarm", 0, 4911)["frames"][-1]["green"] < 17
    with pytest.raises(ValueError):
        lesson("alarm", 0, 0)


def test_validation_excludes_training_seeds():
    import json
    from pathlib import Path

    from tools.train_alarm import HOLD_OUT, TRAIN

    data = json.loads(
        (Path(__file__).resolve().parents[1] / "genesis" / "alarm.json").read_text("utf8")
    )
    assert set(TRAIN) == set(data["trainingSeeds"])
    assert not set(TRAIN).intersection(HOLD_OUT) and len(HOLD_OUT) == 24
