"""Screen constant simulation parameters against measured video curves.

No video measurements are used in stepping or steering. Select a candidate offline,
then verify its complete trajectory with the ordinary World and all vision rays.
"""

import argparse
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from genesis import kernels as k
from genesis.model import HZ, Config
from genesis.world import World


class ScreeningWorld(World):
    """CPU classic only. Disconnected rays affect eye decoration, not decisions."""

    def decide(self):
        assert not self.cfg.eco and self.gpu is None
        n = self.n
        k.inputs(n, self.s, self.act, False, False, self.side, self.head, self.nxt)
        k.eyes_grid(n, self.s, self.b, self.g, self.side, self.head, self.nxt, self.eye)
        k.see_linked(n, self.side, self.head, self.nxt, self.eye, self.act, self.g)
        k.infer(n, self.g, self.act)


def evaluate(cfg, fast=True):
    w = (ScreeningWorld if fast else World)(cfg)
    for _ in range(900):
        w.run(HZ)
        if min(w.pops) == 0:
            break
    assert w.rescues == 0 and w.added == 0
    return [r[1:3] for r in w.history]


def candidate(params):
    seed, digestion, metabolism, fertility, feeding, density, red, cap_red, mutation = params
    cfg = Config(
        seed=seed,
        green=250,
        red=red,
        cap_green=750,
        cap_red=cap_red,
        backend="cpu",
        density=density,
        mutation=mutation,
        digestion=digestion,
        metabolism=metabolism,
        fertility=fertility,
        feeding=feeding,
    )
    return cfg


RUNS = BASE / "artifacts" / "fit"


def trial(params):
    cfg = candidate(params)
    name = "-".join(map(str, params))
    path = RUNS / (name + ".json")
    if path.exists():
        return name
    vals = evaluate(cfg)
    path.write_text(json.dumps({"cfg": asdict(cfg), "series": vals}, separators=(",", ":")))
    return name


def targets():
    file = BASE / "reports" / "reference-curve.csv"
    if not file.exists():
        file = BASE / "artifacts" / "reference-curve.csv"
    with file.open() as f:
        data = list(csv.DictReader(f))
    tt = np.array([round(float(x["tick"]) / 60) for x in data])
    yz = np.array([[float(x["greenFraction"]), float(x["redFraction"])] for x in data])
    return tt, yz


def assess(path, tt, yz):
    d = json.loads(path.read_text())
    cfg = Config(**d["cfg"])
    h = np.asarray(d["series"])
    n = len(h) - 1
    x = h[np.minimum(tt, n)] / cfg.limits
    early = np.mean(np.abs(x[:12] - yz[:12]))
    mae = np.mean(np.abs(x - yz), axis=0)
    corr = [np.corrcoef(x[:, k], yz[:, k])[0, 1] if x[:, k].std() > 0 else 0 for k in (0, 1)]
    score = (
        mae.mean()
        + early * 0.2
        + min(1, abs(870 - n) / 450) * 0.2
        + (0.0 if h[n, 1] == 0 else 0.14)
        - 0.08 * np.mean(corr)
    )
    return {
        "score": round(float(score), 6),
        "params": path.stem,
        "duration": n,
        "green": int(h[-1, 0]),
        "red": int(h[-1, 1]),
        "earlyMAE": round(float(early), 4),
        "greenMAE": round(float(mae[0]), 4),
        "redMAE": round(float(mae[1]), 4),
        "greenR": round(float(corr[0]), 4),
        "redR": round(float(corr[1]), 4),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--grid", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--verify", help="Candidate name from the table")
    args = parser.parse_args()
    RUNS.mkdir(exist_ok=True, parents=True)
    if args.grid:
        grid = json.loads(args.grid.read_text("utf8"))
        trials = grid.get("trials") or [[s, *p] for s in grid["seeds"] for p in grid["params"]]
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            for i, tag in enumerate(ex.map(trial, trials), 1):
                if i % 8 == 0 or i == len(trials):
                    print(f"{i}/{len(trials)}", tag, flush=True)
    tt, yz = targets()
    scores = sorted(
        [assess(p, tt, yz) for p in RUNS.glob("*.json")], key=lambda item: item["score"]
    )
    if not scores:
        return
    with (RUNS.parent / "fit.csv").open("w", newline="") as f:
        table = csv.DictWriter(f, fieldnames=list(scores[0]))
        table.writeheader()
        table.writerows(scores)
    print(len(scores), "trials", scores[:3], flush=True)
    if args.verify:
        data = json.loads((RUNS / (args.verify + ".json")).read_text())
        cfg = Config(**data["cfg"])
        h = evaluate(cfg, False)
        assert h == data["series"]
        print("Reproduced with every ray enabled", cfg, h[-1])


if __name__ == "__main__":
    main()
