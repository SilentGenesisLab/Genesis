"""Select actual evolved genomes and freeze the opening colony. No steering code."""

import json
import sys
from collections import namedtuple
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np

from genesis.model import AGE, FED, HZ, KIDS, KIND, Config
from genesis.storage import save, snapshot
from genesis.world import World

Sample = namedtuple("Sample", "index fitness")


def pool(w, kind):
    inds = np.flatnonzero(w.b[: w.n, KIND] == kind)
    scores = w.b[inds, KIDS] * 2 + w.b[inds, FED] + w.s[inds, AGE] / 25
    candidates = [Sample(i, (float(score),)) for i, score in zip(inds, scores)]
    selected = w.tb.elite(candidates, min(len(inds), 80))
    diverse = []
    for row in selected:
        dna = w.g[row.index]
        if not any(np.array_equal(dna, v) for v in diverse):
            diverse.append(dna)
        if len(diverse) >= 16:
            break
    return [g.tolist() for g in diverse]


root = Path(__file__).resolve().parents[1]
bank = {}
for mode, start, seed, steps in [("classic", "empty", 314, 480), ("eco", "random", 7, 360)]:
    w = World(Config(seed=seed, mode=mode, start=start))
    for t in range(60, steps + 1, 60):
        w.run(HZ * 60)
        print(mode, t, w.pops, w.maxgen, w.history[-1][11:14], flush=True)
        if t >= 240 and min(w.pops) > 10:
            save(root / "artifacts" / f"{mode}-{t}.npz", snapshot(w))
    assert min(w.pops) > 10
    bank[mode] = {str(j): pool(w, j) for j in (0, 1)}
    if mode == "classic":
        w.configure({"rescue": True})
        save(root / "genesis" / "colony.npz", snapshot(w))
(root / "genesis" / "bank.json").write_text(json.dumps(bank, separators=(",", ":")), "utf-8")
