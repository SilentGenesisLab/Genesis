"""Short, isolated teaching experiments using the ordinary CPU world.

Only initial conditions are constructed. After step zero, the same kernels,
genes, energy rules and random reproduction as the main simulation take over.
"""

from functools import lru_cache

import numpy as np

from .alarm import DURATION, callers, play, summary
from .evolution import connect, links
from .model import (
    BIAS,
    CD,
    EATEN,
    FED,
    HZ,
    KIND,
    NE,
    PROG,
    RAD,
    REST,
    THRUST,
    TURN,
    A,
    Config,
    E,
    V,
    X,
    Y,
)
from .world import World

FRAMES_PER_S = 15
NAMES = ("energy", "digestion", "vision", "heritage", "alarm")


def prepare(topic, level, seed=4911):
    if topic not in NAMES or type(level) is not int or level not in (0, 1, 2):
        raise ValueError("未知的教学实验或选项")
    if topic == "alarm":
        if type(seed) is not int or not 4911 <= seed <= 4934:
            raise ValueError("未知的测试种子")
        return play(seed, level), 19, DURATION
    args = {"seed": 46, "green": 1, "red": 0, "cap_green": 1, "cap_red": 1, "backend": "cpu"}
    if topic == "energy":
        args["light"] = (0.0, 1.0, 2.0)[level]
        seconds = 12
    elif topic == "digestion":
        args.update(green=6, red=1, cap_green=6, digestion=(0, 1.5, 3)[level])
        seconds = 7
    elif topic == "vision":
        args.update(green=3, red=1, cap_green=3)
        seconds = 9
    else:
        args.update(cap_green=128, fertility=3.0, mutation=(0.0, 1.0, 2.0)[level])
        seconds = 26
    w = World(Config(**args))
    w.s[: w.n, PROG] = 0
    w.s[: w.n, A] = 0
    w.s[: w.n, E] = 100
    h = w.n - 1
    if topic == "energy":
        w.s[h, [X, Y, E]] = [50, 160, 38]
        connect(w.g[h], BIAS, THRUST, 1.55)
    elif topic == "digestion":
        w.s[:6, X] = np.arange(6) * 43 + 70
        w.s[:6, Y] = 160
        w.s[h, [X, Y, E]] = [24, 160, 26]
        connect(w.g[h], BIAS, THRUST, 0.61)
    elif topic == "vision":
        w.s[:3, :2] = [[118, 175], [201, 174], [280, 148]]
        w.s[h, :2] = [34, 151]
        if level < 2:
            connect(w.g[h], BIAS, THRUST, 0.39)
        if level:
            for ray in range(24):
                connect(w.g[h], ray, TURN, (ray - 11.5) * 0.048)
                if level == 2:
                    connect(w.g[h], ray, THRUST, 0.38)
    else:
        w.s[h, [X, Y, PROG]] = [160, 160, 0.85]
    w.history.clear()
    w.record()
    return w, h + 1, seconds


def rounded(array):
    return np.asarray(array, dtype=float).round(4).tolist()


@lru_cache(maxsize=6)
def lesson(topic, level, seed=4911):
    w, uid, seconds = prepare(topic, level, seed)
    h = uid - 1
    data = {
        "topic": topic,
        "level": level,
        "seconds": seconds,
        "fps": FRAMES_PER_S,
        "side": w.side,
        "body": rounded(w.g[h, :12]),
        "edges": rounded(links(w.g[h])),
        "uid": uid,
        "frames": [],
    }
    for j in range(FRAMES_PER_S * seconds + 1):
        if j:
            w.run(HZ // FRAMES_PER_S)
        # Sample exactly at a decision boundary, before the next movement.
        # The classic perception pass reads current positions and has no memory.
        if topic == "vision":
            w.decide()
        i = w.index(uid)
        assert i >= 0 and w.rescues == 0 and w.added == 0
        s, b = w.s[i], w.b[i]
        # Equal-sized members of each guild. Negative radius denotes consumers.
        agents = np.column_stack(
            (w.s[: w.n, :3], w.g[: w.n, RAD] * np.where(w.b[: w.n, KIND], -1.0, 1.0))
        )
        data["frames"].append(
            {
                "bodies": rounded(agents),
                "main": i,
                "energy": round(float(s[E]), 2),
                "speed": round(float(s[V]), 2),
                "progress": round(float(s[PROG]), 4),
                "rest": bool(s[REST]),
                "cd": round(float(s[CD]), 3),
                "kills": int(b[EATEN]),
                "fed": int(b[FED]),
                "births": w.births,
                "gen": w.maxgen,
                "active": int(np.count_nonzero(w.s[: w.n, V] > 5)),
                "linked": int(np.count_nonzero(w.g[: w.n, NE])),
                "nodes": rounded(w.act[i]) if topic == "vision" else [],
            }
        )
        if topic == "alarm":
            data["frames"][-1].update(summary(w), senders=callers(w))
    return data
