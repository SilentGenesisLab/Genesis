"""Small, acyclic brains that can grow by splitting a link.

A DEAP toolbox owns a private RNG. Calling global random.seed() would couple
independent worlds whenever a child is born.
"""

import math

import numpy as np
from deap import base, tools
from numba import njit
from numba.extending import register_jitable

from .model import (
    BASE,
    BIAS,
    BORN,
    DEFAULT,
    FOV,
    GEN,
    HIDDEN,
    HIGH,
    HP,
    ID,
    INPUTS,
    KIDS,
    KIND,
    LOW,
    MAX_LINK,
    MUT,
    NE,
    NG,
    NH,
    NODES,
    OUT,
    OUTPUTS,
    PARENT,
    PROG,
    RAD,
    RAYS,
    ROOT,
    SPEC,
    THRUST,
    A,
    E,
    X,
    Y,
)


@register_jitable
def links(g):
    return g[BASE : BASE + int(g[NE]) * 3].reshape(-1, 3)


@register_jitable
def connect(g, src, dst, weight):
    """Insert into topological order. Each end point pair can occur once."""
    n = int(g[NE])
    if n == MAX_LINK or src >= dst or src >= OUT or dst < INPUTS:
        return False
    a = g[BASE:].reshape(MAX_LINK, 3)
    i = n
    while i and a[i - 1, 1] > dst:
        i -= 1
    k = i - 1
    while k >= 0 and a[k, 1] == dst:
        if a[k, 0] == src:
            return False
        k -= 1
    if n > i:
        a[i + 1 : n + 1] = a[i:n].copy()
    a[i, 0], a[i, 1], a[i, 2] = src, dst, min(6, max(-6, weight))
    g[NE] = n + 1
    return True


@register_jitable
def grow(g, rng):
    """Replace u→out by u→tanh→out, keeping the outgoing weight."""
    if g[NH] >= HIDDEN or not g[NE] or g[NE] >= MAX_LINK:
        return False
    edges = links(g)
    options = np.flatnonzero(edges[:, 1] >= OUT)
    if not len(options):
        return False
    k = options[rng.integers(0, len(options))]
    src = edges[k, 0]
    node = INPUTS + int(g[NH])
    edges[k, 0] = node
    g[NH] += 1
    return connect(g, int(src), node, 1.0)


@register_jitable
def new_link(g, eco, rng):
    for _ in range(6):
        n = int(g[NH])
        if n and rng.random() < 0.36:
            dst = INPUTS + rng.integers(0, n)
        else:
            dst = OUT + rng.integers(0, OUTPUTS if eco and rng.random() < 0.45 else 2)
        u = rng.random()
        if u < 0.17:
            src = BIAS
        elif n and u < 0.33 and dst > INPUTS:
            src = INPUTS + rng.integers(0, min(n, dst - INPUTS))
        else:
            src = rng.integers(0, INPUTS if eco else RAYS)
        if connect(g, src, dst, rng.normal(0, 1.45)):
            return True
    return False


def founder(kind, eco, rng, sparse=False):
    g = np.zeros(NG, np.float32)
    g[:NH] = DEFAULT[kind]
    if not sparse:
        for dst in range(OUT, OUT + (OUTPUTS if eco else 2)):
            connect(g, BIAS, dst, rng.normal(0, 0.70))
        for _ in range(18 if eco else 9):
            new_link(g, eco, rng)
        if eco:
            for _ in range(3):
                grow(g, rng)
    return g


@register_jitable
def mutate(g, kind, eco, scale, rng):
    """DEAP in-place mutation operator, returning a single-child tuple."""
    rate = scale * float(g[MUT])
    if rate <= 0:
        return (g,)
    if g[NE] and rng.random() < 0.55 * rate:
        a = links(g)
        k = rng.integers(0, len(a))
        a[k, 2] = min(6, max(-6, a[k, 2] + rng.normal(0, 0.48)))
    if not g[NE] and rng.random() < 0.75 * rate:
        # A sparse brain can acquire basal drive without needing an image.
        connect(g, BIAS, THRUST, rng.uniform(-0.3, 2.0))
    if rng.random() < (0.58 if g[NE] < 5 else 0.12) * rate:
        new_link(g, eco, rng)
    if rng.random() < 0.064 * rate:
        grow(g, rng)
    if eco and rng.random() < 0.34 * rate:
        k = rng.integers(0, NH)
        v = DEFAULT[kind, k]
        g[k] = min(v * HIGH[k], max(v * LOW[k], g[k] * math.exp(rng.normal(0, 0.065))))
        g[FOV] = min(math.tau, g[FOV])
    return (g,)


def toolbox(rng):
    tb = base.Toolbox()
    tb.register("individual", founder, rng=rng)
    tb.register("clone", np.copy)
    tb.register("mutate", mutate, rng=rng)
    tb.register("offspring", offspring, rng=rng)
    tb.register("elite", tools.selBest, fit_attr="fitness")
    return tb


def validate_genome(vector, kind):
    if type(kind) is not int or kind not in (0, 1):
        raise ValueError("种族编号无效")
    g = np.asarray(vector, dtype=np.float32)
    if g.shape != (NG,) or not np.isfinite(g).all():
        raise ValueError("无效的基因组")
    if (
        (g[:NH] < DEFAULT[kind] * LOW - 1e-5).any()
        or (g[:NH] > DEFAULT[kind] * HIGH + 1e-5).any()
        or g[FOV] > math.tau + 1e-5
    ):
        raise ValueError("身体参数越界")
    if not (
        0 <= g[NE] <= MAX_LINK
        and 0 <= g[NH] <= HIDDEN
        and int(g[NE]) == g[NE]
        and int(g[NH]) == g[NH]
    ):
        raise ValueError("网络规模无效")
    last, seen = 0, set()
    for u, v, w in links(g):
        if not (
            0 <= u < INPUTS + g[NH]
            and u < v
            and int(u) == u
            and int(v) == v
            and (INPUTS <= v < INPUTS + g[NH] or OUT <= v < NODES)
            and v >= last
            and (u, v) not in seen
            and abs(w) <= 6.01
        ):
            raise ValueError("网络连接无效")
        seen.add((u, v))
        last = v
    g = g.copy()
    g[BASE + 3 * int(g[NE]) :] = 0
    return g


@njit(cache=True, nogil=True)
def offspring(pool, s, b, g, start, uid, step, eco, scale, side, slots, branch, family, rng):
    """Large worlds: mutate children in parent lottery order, using the same RNG."""
    size = 0
    generation = 0
    for i in pool:
        kind = b[i, KIND]
        if slots[kind] <= 0:
            continue
        slots[kind] -= 1
        child = start + size
        size += 1
        ident = uid + size
        g[child] = g[i]
        mutate(g[child], kind, eco, scale, rng)
        angle = rng.uniform(-math.pi, math.pi)
        r = g[child, RAD]
        reach = (g[i, RAD] + r) * 0.91
        s[i, PROG] = 0.0
        if eco:
            s[i, E] *= 0.5
            energy = s[i, E]
        else:
            energy = 86.0 if kind else 100.0
        s[child, :] = 0.0
        s[child, X] = min(side - r, max(r, s[i, X] + math.cos(angle) * reach))
        s[child, Y] = min(side - r, max(r, s[i, Y] + math.sin(angle) * reach))
        s[child, A] = angle
        s[child, E] = energy
        s[child, HP] = 1.0
        b[i, KIDS] += 1
        b[child, :] = 0
        b[child, ID] = ident
        b[child, KIND] = kind
        b[child, PARENT] = b[i, ID]
        b[child, ROOT] = b[i, ROOT]
        b[child, GEN] = b[i, GEN] + 1
        generation = max(generation, b[child, GEN])
        b[child, BORN] = step
        if g[child, NH] > g[i, NH]:
            branch += 1
            b[child, SPEC] = branch
        else:
            b[child, SPEC] = b[i, SPEC]
        q = ident % len(family)
        family[q, 0] = ident
        family[q, 1] = b[i, ID]
        family[q, 2] = kind
        family[q, 3] = b[child, SPEC]
        family[q, 4] = b[child, GEN]
        family[q, 5] = step
        family[q, 6] = 0
        if slots[0] == 0 and slots[1] == 0:
            break
    return size, branch, generation
