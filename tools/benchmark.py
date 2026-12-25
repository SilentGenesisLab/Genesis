"""Compare throughput excluding imports/JIT. Use fixed elapsed simulated steps."""

import json
import platform
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np

from genesis.model import HZ, Config
from genesis.server import pack
from genesis.world import World


def bench(n, backend, steps):
    red = round(n / 11)
    w = World(Config(green=n - red, red=red, backend=backend, seed=314, start="adapted"))
    buf = np.empty((w.cfg.capacity, 12), np.float32)
    w.run(12)
    pack(w.n, w.s, w.b, w.g, buf)
    _ = buf[: w.n].tobytes()
    t = time.perf_counter()
    total = 0
    samples = []
    for _ in range(steps):
        before = time.perf_counter()
        total += w.n
        w.step()
        samples.append(time.perf_counter() - before)
    elapsed = time.perf_counter() - t
    assert np.isfinite(w.s[: w.n]).all() and w.n == w.uid - w.deaths
    start = time.perf_counter()
    for i in range(10):
        pack(w.n, w.s, w.b, w.g, buf)
        _ = buf[: w.n].tobytes()
    return {
        "requested": n,
        "final": w.n,
        "backend": w.backend,
        "device": w.gpu.device if w.gpu else platform.processor(),
        "steps": steps,
        "wallS": elapsed,
        "hz": steps / elapsed,
        "relative": steps / HZ / elapsed,
        "agentsPerS": total / elapsed,
        "p95ms": float(np.percentile(samples, 95)) * 1000,
        "packMs": (time.perf_counter() - start) * 100,
    }


if __name__ == "__main__":
    results = []
    for n in (1100, 10000, 100000):
        for backend in ("cpu", "cuda"):
            v = bench(n, backend, 1200 if n == 1100 else 600 if n == 10000 else 240)
            print(json.dumps(v), flush=True)
            results.append(v)
    Path("artifacts").mkdir(exist_ok=True)
    Path("artifacts/bench.json").write_text(json.dumps(results, indent=2), "utf-8")
