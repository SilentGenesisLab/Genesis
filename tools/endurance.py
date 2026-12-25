"""Fixed-parameter natural co-existence trials. No rescue or population injection."""

import argparse
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from genesis.model import HZ
from genesis.presets import video_config
from genesis.world import COLUMNS, World


def measure(test):
    cap, seed, seconds = test
    cfg = replace(video_config(seed=seed, profile="cycles"), cap_red=cap, profile="")
    world = World(cfg)
    folder = BASE / "artifacts" / "endurance"
    folder.mkdir(exist_ok=True, parents=True)
    out = folder / f"{seed}-{cap}.csv"
    low = world.pops.copy()
    with out.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        writer.writerow(world.history[0])
        for i in range(1, seconds + 1):
            world.run(HZ)
            assert (
                not world.rescues
                and not world.added
                and world.uid - world.deaths == sum(world.pops)
            )
            low = [min(x, y) for x, y in zip(low, world.pops)]
            writer.writerow(world.history[-1])
            if i % 300 == 0:
                f.flush()
            if min(low) == 0:
                break
    data = {
        "cfg": asdict(cfg),
        "backend": world.backend,
        "seconds": i,
        "final": world.pops,
        "low": low,
        "generation": world.maxgen,
        "births": world.births,
        "kills": world.kills,
        "rescues": world.rescues,
        "added": world.added,
    }
    print(seed, cap, i, world.pops, low, world.maxgen, world.kills, flush=True)
    out.with_suffix(".json").write_text(json.dumps(data, indent=2), "utf8")
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--seconds", type=int, default=3600)
    p.add_argument("--workers", type=int, default=4)
    opt = p.parse_args()
    tests = [(cap, seed, opt.seconds) for seed in [7536, 88] for cap in [50, 80, 110, 150]]
    with ProcessPoolExecutor(max_workers=opt.workers) as ex:
        data = list(ex.map(measure, tests))
    (BASE / "artifacts" / "endurance.json").write_text(json.dumps(data, indent=2), "utf8")
