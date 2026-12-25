"""Install a conditioned demonstration after an unassisted from-scratch rerun."""

import argparse
import csv
import json
import shutil
import sys
from dataclasses import replace
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from genesis.model import HZ, Config
from genesis.presets import DATA
from genesis.world import COLUMNS, World


def main(chosen, sources):
    chosen = chosen.resolve()
    dst = BASE / "reports"
    source = json.loads((chosen / "best.json").read_text("utf8"))
    assert source["end"] == 900
    cfg = Config(**source["particles"][0])
    assert cfg.start == "empty" and not cfg.rescue and cfg.substreams
    history = []
    for d in sources:
        with (d / "sampling.csv").open() as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == json.loads((d / "best.json").read_text("utf8"))["total"]
        history.extend([{"search": d.name, **row} for row in rows])
    assert chosen in [d.resolve() for d in sources]
    w = World(replace(cfg, backend="auto", profile="trace"))
    w.run(900 * HZ)
    assert [r[1:3] for r in w.history] == source["series"]
    assert w.added == w.rescues == 0 and w.pops[0] > 0 and w.pops[1] == 0
    print("Matched 901 rows", w.pops, w.maxgen, w.births, w.kills, w.interventions, flush=True)
    record = {k: v for k, v in source.items() if k != "particles"}
    record["eventTick"] = next(x[0] for x in w.interventions if x[1] == "extinct" and x[2] == 1)
    assert (record["eventTick"] + HZ - 1) // HZ == source["extinction"]
    record.update(total=len(history), particles=source["particles"][:1], selected=chosen.name)
    with (dst / "sampling.csv").open("w", newline="") as f:
        log = csv.DictWriter(f, fieldnames=list(history[0]))
        log.writeheader()
        log.writerows(history)
    (dst / "conditioned.json").write_text(json.dumps(record, separators=(",", ":")), "utf8")
    keys = (*DATA["outcome"].keys(), "substreams")
    DATA["trace"] = {k: getattr(cfg, k) for k in keys}
    (BASE / "genesis/video.json").write_text(json.dumps(DATA, indent=2) + "\n", "utf8")
    target = BASE / "artifacts/trace.csv"
    with target.open("w", newline="", encoding="utf-8-sig") as f:
        output = csv.writer(f)
        output.writerow(COLUMNS)
        output.writerows(w.history)
    shutil.copyfile(target, dst / target.name)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("chosen", type=Path, help="folder containing a verified best.json")
    p.add_argument("--logs", nargs="+", type=Path)
    a = p.parse_args()
    main(a.chosen, a.logs or [a.chosen])
