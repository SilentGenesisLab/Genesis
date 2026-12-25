"""Run seeds until first extinction, without rescue. No targets fed into the worlds."""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dataclasses import asdict

from genesis.model import HZ, Config
from genesis.storage import save, snapshot
from genesis.world import World

seeds = [int(i) for i in sys.argv[1:]] or [7, 314, 42, 1, 2, 3, 4, 5, 6, 8, 9, 10]
folder = Path("artifacts/calibration")
folder.mkdir(parents=True, exist_ok=True)
for seed in seeds:
    start = time.perf_counter()
    w = World(Config(seed=seed, backend="cuda", rescue=False))
    for t in range(1, 961):
        w.run(HZ)
        if t == 750 and seed == 10:
            w.cfg.backend = "auto"
            save(folder / "crisis.npz", snapshot(w))
            w.cfg.backend = "cuda"
        if not min(w.pops):
            break
    (folder / f"{seed}.json").write_text(
        json.dumps({"cfg": asdict(w.cfg), "series": list(w.history), "backend": w.backend})
    )
    print(seed, t, w.pops, w.maxgen, round(time.perf_counter() - start, 1), flush=True)
