"""Build an offline, inspectable report from the seed and benchmark runs."""

import csv
import json
import shutil
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
src, dst = BASE / "artifacts", BASE / "reports"
dst.mkdir(exist_ok=True)
series = {}
for p in sorted((src / "calibration").glob("*.json"), key=lambda f: int(f.stem)):
    rows = json.loads(p.read_text("utf8"))["series"]
    assert rows and all(r[14] == 0 and r[0] == index * 60 for index, r in enumerate(rows))
    series[p.stem] = [[int(r[0] // 60), r[1], r[2], r[9], r[7], r[13]] for r in rows]

if not series:
    raise SystemExit("No calibration runs. Run tools/calibrate.py first.")

with (dst / "natural.csv").open("w", encoding="utf-8", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["seed", "second", "green", "red", "maxGeneration", "kills", "meanLinks"])
    for seed, rows in series.items():
        for row in rows:
            writer.writerow([seed, *row])
for f in (
    "bench.json",
    "contest.csv",
    "alarm-training.csv",
    "alarm.csv",
    "signals.csv",
    "soak/report.json",
    "soak/series.csv",
    "scale.json",
    "browser-scale.json",
    "reference-curve.csv",
):
    if (src / f).exists():
        shutil.copyfile(src / f, dst / f.replace("/", "-"))
with (dst / "signals.csv").open() as f:
    signals = list(csv.DictReader(f))
with (dst / "contest.csv").open() as f:
    contest = list(csv.DictReader(f))
if (src / "endurance.json").exists():
    shutil.copyfile(src / "endurance.json", dst / "endurance.json")
    records = json.loads((dst / "endurance.json").read_text())
    with (dst / "endurance.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["seed", "capRed", "second", "green", "red", "generation", "kills", "births", "rescues"]
        )
        for item in records:
            cfg = item["cfg"]
            seed, cap = cfg["seed"], cfg["cap_red"]
            assert item["added"] == item["rescues"] == 0
            with (src / "endurance" / f"{seed}-{cap}.csv").open() as rows:
                for i, r in enumerate(csv.DictReader(rows)):
                    assert int(r["step"]) == 60 * i and int(r["rescues"]) == 0
                    writer.writerow(
                        [
                            seed,
                            cap,
                            i,
                            r["green"],
                            r["red"],
                            r["generation"],
                            r["kills"],
                            r["births"],
                            r["rescues"],
                        ]
                    )
                assert i == item["seconds"]
with (dst / "endurance.json").open() as f:
    records = json.load(f)
with (dst / "alarm.csv").open() as f:
    alarm = list(csv.DictReader(f))
with (dst / "alarm-training.csv").open() as f:
    training = list(csv.DictReader(f))
assert len(alarm) == 72 and len(training) == 38
assert {int(x["seed"]) for x in alarm} == set(range(4911, 4935))
template = (BASE / "tools/report.html").read_text("utf8")
template = template.replace("__ALARM__", json.dumps(alarm, separators=(",", ":"))).replace(
    "__TRAINING__", json.dumps(training, separators=(",", ":"))
)
template = template.replace("__ENDURANCE__", json.dumps(records, separators=(",", ":")))
template = template.replace("__SIGNALS__", json.dumps(signals, separators=(",", ":"))).replace(
    "__CONTEST__", json.dumps(contest, separators=(",", ":"))
)
(dst / "experiments.html").write_text(
    template.replace("__DATA__", json.dumps(series, separators=(",", ":"))), "utf8"
)
