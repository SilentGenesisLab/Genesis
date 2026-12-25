"""Offline conditional sampling of simulation trajectories.

A particle is a prefix of an immutable random seed, with one optional PCG64
substream per 64 births. At each round we sample extensions, evaluate them over
a short overlapping horizon, and keep a diverse beam. Positions, neurons,
event probabilities and ecological parameters are never edited in a branch.
The final sample must replay from initial conditions under the unmodified World.

This is an in-sample reconstruction, NOT a predictive test. The ordinary
single-seed presets and independent trials remain separate controls.
"""

import argparse
import csv
import json
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from genesis.model import HZ, Config
from genesis.storage import load, save, snapshot
from genesis.world import STREAM_BLOCK, World
from tools.fit_video import ScreeningWorld, candidate, targets

ROOTS = [
    "7307-2-1-1.95-0.65-0.64-17-150-0.75",
    "23-2-1-1.8-0.75-0.6-17-150-0.7",
    "9139-2-1-1.8-0.75-0.6-17-150-0.7",
    "112-1.8-1-1.85-0.8-0.58-17-150-0.65",
    "8681-1.8-0.95-1.8-0.65-0.6-17-150-0.7",
    "5246-2-1-1.8-0.75-0.6-17-150-0.7",
    "5246-2.3-1-1.9-0.75-0.65-17-150-0.7",
    "7994-1.5-0.95-1.9-0.6-0.62-17-150-0.85",
    "71-1.8-0.9-1.8-0.65-0.6-17-150-0.7",
    "103-1.5-0.85-1.85-0.85-0.68-17-150-0.65",
]


def initial(args):
    spec, folder, start, k = args
    if isinstance(spec, str):
        cfg = candidate([float(x) if "." in x else int(x) for x in spec.split("-")])
    else:
        cfg = Config(**spec)
    w = ScreeningWorld(cfg)
    w.run(start * HZ)
    path = folder / f"root{k}.npz"
    save(path, snapshot(w))
    return path


def extend(args):
    origin, name, nonce, pivot, until = args
    w = load(origin)
    w.__class__ = ScreeningWorld
    start = w.clock // HZ
    if nonce:
        block = (w.births // STREAM_BLOCK) + 1
        prefix = tuple((b, n) for b, n in w.cfg.substreams if b < block)
        w.cfg = replace(w.cfg, substreams=prefix + ((block, nonce),))
    w.run((pivot - start) * HZ)
    save(name, snapshot(w))
    w.run((until - pivot) * HZ)
    assert w.added == w.rescues == 0
    return name, asdict(w.cfg), np.asarray([r[1:3] for r in w.history], np.int32)


def score(y, when, ref, start, target=864):
    stop = len(y) - 1
    ok = when <= stop
    t = when[ok]
    d = np.abs(y[t] / [750, 150] - ref[ok])
    # Keep good prefixes; emphasize the near future, including the steep troughs.
    wt = np.where(t <= start, 0.55, 1.5)
    value = float(np.mean(wt[:, None] * (d + 0.6 * d**2))) / wt.mean()
    ext = np.flatnonzero(y[:, 1] == 0)
    end = int(ext[0]) if len(ext) else -1
    if np.any(y[:, 0] == 0):
        value += 1.0
    if stop >= 885:
        value += min(0.55, abs(target - end) * 0.003) if end >= 0 else 0.4
    elif 0 <= end < 850:
        value += 0.55
    return float(value), end, np.round(d.mean(axis=0) * 100, 3).tolist()


def search(opt):
    when, ref = targets()
    out = opt.output
    out.mkdir(exist_ok=True, parents=True)
    rng = np.random.default_rng(opt.sampler)
    roots = ROOTS if opt.resume is None else json.loads(opt.resume.read_text("utf8"))["particles"]
    results = []
    with (
        tempfile.TemporaryDirectory(prefix="genesis-condition-") as d,
        ProcessPoolExecutor(max_workers=opt.workers) as pool,
    ):
        folder = Path(d)
        parents = list(pool.map(initial, [(p, folder, opt.start, i) for i, p in enumerate(roots)]))
        for start in range(opt.start, 900, opt.stride):
            until = min(900, start + opt.horizon)
            pivot = min(until, start + opt.stride)
            samples = []
            for p, parent in enumerate(parents):
                for j in range(opt.branches):
                    salt = 0 if j == 0 else int(rng.integers(1, 2**32))
                    name = folder / f"{start}-{p}-{j}.npz"
                    samples.append((parent, name, salt, pivot, until))
            ranked = []
            for u, (name, cfg, y) in zip(samples, pool.map(extend, samples)):
                loss, end, mae = score(y, when, ref, start, opt.target)
                ranked.append((loss, end, mae, name, cfg, y))
                results.append(
                    [
                        start,
                        pivot,
                        until,
                        u[0].stem,
                        name.stem,
                        u[2],
                        cfg["seed"],
                        round(loss, 7),
                        *mae,
                        end,
                        *y[-1].tolist(),
                    ]
                )
            ranked.sort(key=lambda r: r[0])
            best = ranked[0]
            nextgen = []
            seen = set()
            for r in ranked:
                # Distinct near-future histories prevent repeated identical forks.
                sig = r[5][max(0, pivot - 10) : min(until + 1, pivot + 20) : 3].tobytes()
                if sig not in seen:
                    nextgen.append(r)
                    seen.add(sig)
                if len(nextgen) >= opt.width:
                    break
            report = {
                "start": start,
                "target": opt.target,
                "end": until,
                "mae": best[2],
                "extinction": best[1],
                "series": best[5].tolist(),
                "particles": [x[4] for x in nextgen],
                "total": len(results),
            }
            (out / f"round-{start}.json").write_text(
                json.dumps(report, separators=(",", ":")), "utf8"
            )
            (out / "best.json").write_text(json.dumps(report, separators=(",", ":")), "utf8")
            with (out / "sampling.csv").open("w", newline="") as f:
                csv.writer(f).writerows(
                    [
                        [
                            "start",
                            "pivot",
                            "end",
                            "parent",
                            "sample",
                            "salt",
                            "seed",
                            "score",
                            "greenPP",
                            "redPP",
                            "redExtinct",
                            "green",
                            "red",
                        ],
                        *results,
                    ]
                )
            print(
                f"{start:3d} → {until:3d} s",
                len(samples),
                len(nextgen),
                "seed",
                best[4]["seed"],
                "MAE",
                best[2],
                "ext",
                best[1],
                "end",
                best[5][-1].tolist(),
                flush=True,
            )
            parents = [r[3] for r in nextgen]
            for f in folder.glob("*.npz"):
                if f not in parents:
                    f.unlink()
            if until >= 900:
                break
    verify(out / "best.json")


def verify(source):
    data = json.loads(source.read_text("utf8"))
    cfg = Config(**data["particles"][0])
    w = World(cfg)
    w.run(data["end"] * HZ)
    assert [r[1:3] for r in w.history] == data["series"]
    assert w.added == w.rescues == 0
    print("Verified without screen or branching", w.pops, w.births, w.maxgen, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, default=BASE / "artifacts/condition")
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--branches", type=int, default=8)
    p.add_argument("--width", type=int, default=8)
    p.add_argument("--sampler", type=int, default=1024)
    p.add_argument("--start", type=int, default=125)
    p.add_argument("--stride", type=int, default=36)
    p.add_argument("--target", type=int, default=864, help="Approximate first red-free second")
    p.add_argument("--horizon", type=int, default=108)
    p.add_argument("--resume", type=Path)
    p.add_argument("--verify", type=Path)
    args = p.parse_args()
    if args.verify:
        verify(args.verify)
    else:
        assert 0 <= args.start < 900 and 0 < args.stride <= args.horizon
        search(args)
