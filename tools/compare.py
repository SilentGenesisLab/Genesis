"""Build the offline video comparison from measured points and an independent rerun."""

import csv
import json
import shutil
import sys
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from genesis.model import Config
from genesis.presets import DATA, PROFILES


def table(p):
    with p.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def generate():
    src, dst = BASE / "artifacts", BASE / "reports"
    dst.mkdir(exist_ok=True)
    for name in [
        "reference-curve.csv",
        "interleaved.csv",
        "trace.csv",
        "fit.csv",
        "video.csv",
        "cycles.csv",
        "browser-scale.json",
        "scale.json",
    ]:
        if (src / name).is_file():
            shutil.copyfile(src / name, dst / name)
    ref = table(dst / "reference-curve.csv")
    original = [
        [round(float(r["tick"]) / 60), float(r["greenFraction"]), float(r["redFraction"])]
        for r in ref
    ]
    held_rows = table(dst / "interleaved.csv")
    assert len(ref) == 62 and len(held_rows) == 60
    assert not ({r["videoFrame"] for r in ref} & {r["videoFrame"] for r in held_rows})
    holdout = [
        [round(float(r["tick"]) / 60), float(r["greenFraction"]), float(r["redFraction"])]
        for r in held_rows
    ]
    runs = table(dst / "fit.csv")
    experiments = []
    for r in runs:
        parts = [float(x) if "." in x else int(x) for x in r["params"].split("-")]
        experiments.append(parts)
    (dst / "calibration-grid.json").write_text(
        json.dumps({"trials": experiments}, indent=1), "utf8"
    )
    data = {
        profile: measure(profile, src, dst, original, holdout, runs, experiments)
        for profile in PROFILES
    }
    # Mapping from simulation seconds to local mirror presentation time.
    # The first and last intervals use adjacent slopes outside the sampled span.
    sync = [[float(r["tick"]) / 60, int(r["videoFrame"]) / 30] for r in ref]
    template = (BASE / "tools/compare.html").read_text("utf8")
    template = template.replace("__SYNC__", json.dumps(sync, separators=(",", ":")))
    (dst / "alignment.html").write_text(
        template.replace("__DATA__", json.dumps(data, separators=(",", ":"))), "utf8"
    )


def measure(profile, src, dst, original, holdout, runs, experiments):
    cfg = DATA[profile]
    preset = PROFILES[profile]
    candidates = [
        r
        for r, parts in zip(runs, experiments)
        if parts
        == [
            cfg[k]
            for k in [
                "seed",
                "digestion",
                "metabolism",
                "fertility",
                "feeding",
                "density",
                "red",
                "cap_red",
                "mutation",
            ]
        ]
    ]
    assert candidates, "Preset has no measured score"
    row = candidates[0]
    series = table(dst / ("video.csv" if profile == "outcome" else profile + ".csv"))
    assert len(series) == 901 and all(
        int(v["step"]) == i * 60 and int(v["rescues"]) == 0 for i, v in enumerate(series)
    )
    timeline = [
        [int(v["green"]), int(v["red"]), int(v["generation"]), int(v["kills"])] for v in series
    ]
    trials = len(runs)
    if profile == "trace":
        result = json.loads((dst / "conditioned.json").read_text("utf8"))
        assert result["series"] == [x[:2] for x in timeline]
        assert result["particles"][0]["substreams"] == cfg["substreams"]
        for name in cfg:
            assert result["particles"][0][name] == cfg[name], name
        trials = result["total"]
    elif (src / "fit" / (row["params"] + ".json")).is_file():
        selected = json.loads((src / "fit" / (row["params"] + ".json")).read_text())
        assert selected["series"] == [x[:2] for x in timeline[: len(selected["series"])]]
        assert Config(**selected["cfg"]).limits == preset.limits
    raw = np.array(original)
    matched = np.array(timeline)[raw[:, 0].astype(int), :2] / preset.limits
    error = np.abs(matched - raw[:, 1:3]) * 100
    mae = np.mean(error, axis=0).round(1)
    ratio = np.mean(error[raw[:, 0] < 180], axis=0).round(1)
    corr = [round(float(np.corrcoef(matched[:, j], raw[:, 1 + j])[0, 1]), 3) for j in (0, 1)]
    extinction = next((i for i, r in enumerate(timeline) if min(r[:2]) == 0), None)
    data = {
        "cfg": cfg,
        "ref": original,
        "obs": timeline,
        "trials": trials,
        "extinction": extinction,
        "eventTick": result["eventTick"] if profile == "trace" else None,
        "mae": mae.tolist(),
        "early": ratio.tolist(),
        "corr": corr,
    }
    extra = np.array(holdout)
    other = np.array(timeline)[extra[:, 0].astype(int), :2] / preset.limits
    errors = np.abs(other - extra[:, 1:3]) * 100
    data["holdout"] = {
        "ref": holdout,
        "mae": errors.mean(axis=0).round(1).tolist(),
        "early": errors[extra[:, 0] < 180].mean(axis=0).round(1).tolist(),
        "corr": [round(float(np.corrcoef(other[:, k], extra[:, 1 + k])[0, 1]), 3) for k in (0, 1)],
    }
    print("Midpoint frames", data["holdout"]["mae"], data["holdout"]["corr"])
    print(
        "Seed",
        cfg["seed"],
        "MAE (percentage points)",
        mae,
        "Early",
        ratio,
        "Correlation",
        corr,
        "First loss",
        extinction,
        "Final",
        timeline[-1],
    )
    return data


if __name__ == "__main__":
    generate()
