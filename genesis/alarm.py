"""An explicitly structured communication task for the extended ecology.

Three stationary lookouts, each near five producers with no direct visual
inputs wired to their motors. A single consumer traverses a random lane.
The network topology, initial headings and roles are part of the task design.
The five weights are the evolved quantities. No subsequent steering occurs.
"""

import json
import math
from pathlib import Path

import numpy as np

from .evolution import connect
from .model import BIAS, CALL, ID, KIND, MEM, PROG, SA, SIG, THRUST, A, Config, E, X, Y
from .world import World

DURATION = 4
SENTINELS = (1, 7, 13)
CONDITIONS = ("muted", "constant", "signal")


def scenario(seed, weights, signals=True):
    cfg = Config(
        mode="eco",
        seed=seed,
        green=18,
        red=1,
        cap_green=18,
        cap_red=1,
        light=0.0,
        digestion=0.12,
        signals=signals,
        sender="green",
        fertility=0.1,
        backend="cpu",
    )
    w = World(cfg)
    s, g, rng = w.s, w.g, w.rng
    s[: w.n, PROG] = 0
    s[: w.n, E] = 100
    lane = int(rng.integers(0, 3))
    s[18, [X, Y, A]] = [rng.uniform(16, 30), 60 + 100 * lane + rng.uniform(-3, 3), 0.0]
    connect(g[18], BIAS, THRUST, float(rng.uniform(0.65, 0.82)))
    report, threshold, listen, drive, inertia = weights
    for k in range(3):
        for n in range(6):
            i = k * 6 + n
            s[i, X] = 132 + 13 * n + rng.uniform(-1, 1)
            s[i, Y] = 60 + 100 * k + rng.uniform(-2, 2)
            if n == 0:
                s[i, A] = math.pi / 24
                for ray in (0, 1, 22, 23):
                    connect(g[i], ray, CALL, report)
                connect(g[i], BIAS, CALL, threshold)
            else:
                s[i, A] = rng.choice([-1, 1]) * math.pi / 2 + rng.uniform(-0.1, 0.1)
                connect(g[i], SIG, THRUST, listen)
                connect(g[i], BIAS, THRUST, drive)
                connect(g[i], MEM + 1, THRUST, inertia)
    w.history.clear()
    w.record()
    return w


def summary(w):
    greens = w.b[: w.n, KIND] == 0
    receivers = greens & ~np.isin(w.b[: w.n, ID], SENTINELS)
    # An eaten producer contributes zero. The objective also penalizes wasted
    # effort in the lanes with no danger.
    return {
        "green": w.pops[0],
        "receivers": int(receivers.sum()),
        "teamEnergy": round(float(w.s[: w.n, E][greens].sum(dtype=np.float64)), 3),
        "kills": w.kills,
    }


def callers(w):
    rows = w.b[: w.n, ID]
    return [[int(j), round(float(w.s[j, SA]), 4)] for j in np.flatnonzero(np.isin(rows, SENTINELS))]


def play(seed, level):
    config = json.loads(Path(__file__).with_name("alarm.json").read_text("utf-8"))
    weights = config["constant" if level == 1 else "signal"]
    return scenario(seed, weights, signals=level == 2)
