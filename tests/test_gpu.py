import numpy as np
import pytest

from genesis import kernels
from genesis.model import RAD, Config
from genesis.storage import load, save, snapshot
from genesis.world import World

cp = pytest.importorskip("cupy")
try:
    have_device = cp.cuda.runtime.getDeviceCount() > 0
except (RuntimeError, OSError, cp.cuda.runtime.CUDARuntimeError):
    have_device = False
pytestmark = pytest.mark.skipif(not have_device, reason="CUDA unavailable")


def test_cpu_gpu_same_observation():
    worlds = [
        World(Config(seed=200, green=1000, red=100, start="random", mode="eco", backend=name))
        for name in ["cpu", "cuda"]
    ]
    for w in worlds:
        w.decide()
    diff = abs(worlds[0].act - worlds[1].act)
    assert diff.max() < 0.0003


def test_cuda_resume_middecision(tmp_path):
    w = World(Config(seed=19, green=400, red=30, mode="eco", start="random", backend="cuda")).run(
        721
    )
    save(tmp_path / "test.npz", snapshot(w))
    w2 = load(tmp_path / "test.npz")
    for a in [w, w2]:
        a.run(600)
    assert w.n == w2.n and w.history == w2.history
    for field in ["s", "b", "act", "g"]:
        assert np.array_equal(getattr(w, field)[: w.n], getattr(w2, field)[: w2.n])


def test_gpu_broad_and_cpu_fallback():
    w = World(Config(seed=314, green=6000, red=800, backend="cuda"))
    xy = w.xy
    xy[: w.n, :2] = w.s[: w.n, :2]
    xy[: w.n, 2] = w.g[: w.n, RAD]
    xy[:100, :2] = 100
    kernels.centers(w.n, xy, w.side, w.head, w.nxt)
    cpu, counts = w.pairs.copy(), w.counts.copy()
    kernels.broad(w.n, xy, w.side, w.head, w.nxt, cpu, counts)
    w.gpu.neighbors(w.n, w.side, w.head, w.nxt, xy, w.pairs, w.counts)
    assert np.all(w.counts[: w.n] == counts[: w.n])
    assert (cpu[: w.n, 0] == w.pairs[: w.n, 0]).all()
    for i in range(w.n):
        m = min(8, cpu[i, 0])
        assert np.array_equal(cpu[i, 1 : m + 1], w.pairs[i, 1 : m + 1])
    assert cpu[0, 0] >= 99
