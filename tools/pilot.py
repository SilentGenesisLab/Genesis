"""Exploratory runs for offline balancing. Archives contain real observations."""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import argparse
from dataclasses import asdict

from genesis.model import HZ, Config
from genesis.world import COLUMNS, World

p = argparse.ArgumentParser()
p.add_argument("--mode", default="classic")
p.add_argument("--start", default="empty")
p.add_argument("--seeds", default="42")
p.add_argument("--duration", type=int, default=480)
p.add_argument("--period", type=int, default=30)
p.add_argument("--extra", default="{}")
p.add_argument("--label", default="pilot")
args = p.parse_args()
Path("artifacts").mkdir(exist_ok=True)
for seed in map(int, args.seeds.split(",")):
    w = World(Config(seed=seed, mode=args.mode, start=args.start, **json.loads(args.extra)))
    t = time.monotonic()
    for j in range(args.duration // args.period):
        w.run(args.period * HZ)
        h = w.history[-1]
        print(
            seed,
            w.clock // 60,
            *w.pops,
            "gen",
            w.maxgen,
            "move",
            h[11:13],
            "links",
            h[13],
            "kill",
            w.kills,
            "born",
            w.divisions,
            "t",
            round(time.monotonic() - t, 2),
            flush=True,
        )
        if not min(w.pops) and not w.cfg.rescue:
            break
    Path(f"artifacts/{args.label}-{args.mode}-{seed}.json").write_text(
        json.dumps(
            {
                "cfg": asdict(w.cfg),
                "columns": COLUMNS,
                "series": list(w.history),
                "runtime": time.monotonic() - t,
                "backend": w.backend,
            }
        )
    )
