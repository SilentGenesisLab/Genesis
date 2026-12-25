"""Paired common-garden comparison. Opponents, placement and resources fixed per pair."""

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np

from genesis.evolution import founder
from genesis.model import HZ, KIND, PROG, Config, E
from genesis.world import World


def trial(seed, kind, adapted, mode):
    cfg = Config(seed=seed, green=1000, red=100, mode=mode, start="adapted", fertility=0.1)
    w = World(cfg)
    w.s[: w.n, PROG] = 0.0
    if not adapted:
        rng = np.random.default_rng(seed + 332)
        for i in np.flatnonzero(w.b[: w.n, KIND] == kind):
            w.g[i] = founder(kind, cfg.eco, rng)
    w.run(20 * HZ)
    assert w.births == 0
    return {
        "seed": seed,
        "mode": mode,
        "subject": ["green", "red"][kind],
        "cohort": "bank" if adapted else "random",
        "survivors": w.pops[kind],
        "kills": w.kills,
        "fed": w.history[-1][8],
        "remainingEnergy": round(float(w.s[: w.n, E][w.b[: w.n, KIND] == kind].sum()), 3),
    }


if __name__ == "__main__":
    out = Path("artifacts")
    out.mkdir(exist_ok=True)
    results = []
    for mode in ["classic", "eco"]:
        for kind in (0, 1):
            for seed in [73, 121, 293, 577, 1013, 2113]:
                for adapted in (False, True):
                    results.append(trial(seed, kind, adapted, mode))
            print(
                mode,
                kind,
                [(r["survivors"], r["kills"], r["fed"]) for r in results[-12:]],
                flush=True,
            )
    with (out / "contest.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=results[0])
        w.writeheader()
        w.writerows(results)
