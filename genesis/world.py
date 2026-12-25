"""Continuous ecology. No reset, target coordinates, rewards or scripted steering."""

import json
import math
from collections import deque
from dataclasses import replace
from pathlib import Path

import numpy as np

from . import evolution as ev
from . import kernels as k
from .model import (
    AGE,
    BASE,
    BORN,
    CELL,
    CROWD,
    DECISION,
    DEFAULT,
    FED,
    GEN,
    HP,
    HZ,
    ID,
    KIDS,
    KIND,
    LIVE,
    NE,
    NG,
    NH,
    NI,
    NODES,
    NS,
    PARENT,
    PROG,
    RAD,
    ROOT,
    SA,
    SC,
    SIG,
    SPEC,
    A,
    Config,
    E,
    V,
    X,
    Y,
)

HISTORY_SIZE = 1200
FAMILY_SIZE = 131072
STREAM_BLOCK = 64
SCHEMA = 1
COLUMNS = (
    "step",
    "green",
    "red",
    "ageGreen",
    "ageRed",
    "births",
    "deaths",
    "kills",
    "fed",
    "generation",
    "branches",
    "movingGreen",
    "movingRed",
    "meanLinks",
    "rescues",
    "greenDivisions",
    "redDivisions",
    "contactsGreen",
    "contactsRed",
    "meanSpeedGreen",
    "meanSpeedRed",
)


class World:
    def __init__(self, cfg=None, initialize=True):
        self.cfg = cfg or Config()
        self.rng = np.random.default_rng(self.cfg.seed)
        self.tb = ev.toolbox(self.rng)
        self.side = self.cfg.side
        m = self.cfg.capacity
        self.s = np.zeros((m, NS), np.float32)
        self.b = np.zeros((m, NI), np.int64)
        self.g = np.zeros((m, NG), np.float32)
        self.act = np.zeros((m, NODES), np.float32)
        self.eye = np.zeros((m, 7), np.float32)
        self.head = np.empty((self.side // CELL) ** 2, np.int32)
        self.nxt = np.empty(m * 4, np.int32)
        self.offset = np.empty((m, 2), np.float32)
        self.killer = np.empty(m, np.int32)
        self.dead = np.empty(m, bool)
        self.dirty = np.ones(m, bool)
        self.idx = np.empty(m, np.int32)
        self.xy = np.empty((m, 3), np.float32)
        self.pairs = np.empty((m, 9), np.int32)
        self.counts = np.empty(m, np.int32)
        self.many = self.cfg.green + self.cfg.red >= 6000
        if self.many:
            import numba

            numba.set_num_threads(min(8, numba.config.NUMBA_NUM_THREADS))
        self.limits = self.cfg.limits
        self.clock = self.n = self.uid = self.births = self.deaths = self.kills = self.fed = 0
        self.rescues = self.added = self.maxgen = 0
        self.species = 2
        self.pops = [0, 0]
        self.divisions = [0, 0]
        self.history = deque(maxlen=HISTORY_SIZE)
        self.events = deque(maxlen=80)
        self.interventions = deque(maxlen=120)
        self.effects = deque(maxlen=256)
        self.family = np.zeros((FAMILY_SIZE, 7), np.int64)
        self.elites = np.zeros((2, NG), np.float32)
        self.elite_scores = [-1.0, -1.0]
        self.error = ""
        self.gpu = None
        if self.cfg.backend == "cuda" or (
            self.cfg.backend == "auto" and self.cfg.green + self.cfg.red >= 1000
        ):
            try:
                from .cuda import Accelerator

                self.gpu = Accelerator(m, len(self.head))
            except Exception as e:
                if self.cfg.backend == "cuda":
                    raise
                self.error = type(e).__name__
        if initialize:
            self.populate()
            self.record()

    @property
    def backend(self):
        return "CUDA" if self.gpu else "CPU"

    def populate(self):
        cfg = self.cfg
        n = cfg.green + cfg.red
        self.n = self.uid = n
        self.pops = [cfg.green, cfg.red]
        s, b, g = self.s[:n], self.b[:n], self.g[:n]
        b[:, ID] = np.arange(1, n + 1)
        b[:, ROOT] = b[:, ID]
        b[cfg.green :, KIND] = 1
        b[:, SPEC] = b[:, KIND] + 1
        s[:, :2] = self.rng.uniform(10, self.side - 10, (n, 2))
        s[:, A] = self.rng.uniform(-math.pi, math.pi, n)
        s[:, E] = self.rng.uniform(72, 100, n)
        s[:, HP] = 1.0
        s[: cfg.green, PROG] = self.rng.uniform(0, 1, cfg.green)
        # Predators enter near first fission. Even an empty brain must make
        # contact once. All newborns always start at zero progress.
        s[cfg.green :, PROG] = 0.75
        if cfg.start == "empty":
            g[:, :NH] = DEFAULT[b[:, KIND]]
        elif cfg.start == "random":
            for i in range(n):
                g[i] = self.tb.individual(int(b[i, KIND]), cfg.eco)
        else:
            bank = json.loads((Path(__file__).with_name("bank.json")).read_text("utf-8"))[cfg.mode]
            for kind, off, count in ((0, 0, cfg.green), (1, cfg.green, cfg.red)):
                pool = np.array([ev.validate_genome(a, kind) for a in bank[str(kind)]])
                g[off : off + count] = pool[self.rng.integers(len(pool), size=count)]
        if n:
            f = self.family[b[:, ID] % FAMILY_SIZE]
            f[:, 0] = b[:, ID]
            f[:, 2] = b[:, KIND]
            f[:, 3] = b[:, SPEC]
            self.family[b[:, ID] % FAMILY_SIZE] = f
        for kind in range(2):
            if self.pops[kind]:
                self.elites[kind] = g[0 if not kind else cfg.green]

    def event(self, code, kind, uid=0, extra=0):
        item = [self.clock, code, int(kind), int(uid), int(extra)]
        self.events.append(item)
        if code not in ("eat", "branch"):
            self.interventions.append(item)

    def configure(self, changes):
        if not isinstance(changes, dict) or not set(changes) <= set(LIVE):
            raise ValueError("仅允许更新环境参数")
        self.cfg = replace(self.cfg, **changes)
        if self.cfg.eco and ("signals" in changes or "sender" in changes):
            self.s[: self.n, SA : SC + 1] = 0
            self.act[: self.n, SIG : SIG + 3] = 0
        self.event("config", 0)

    def decide(self):
        n = self.n
        s, b, g, a = self.s, self.b, self.g, self.act
        if self.cfg.eco and self.cfg.signals:
            k.centers(n, s, self.side, self.head, self.nxt)
        if self.cfg.eco:
            (k.inputs_many if self.many else k.inputs)(
                n, s, a, True, self.cfg.signals, self.side, self.head, self.nxt
            )
        k.eyes_grid(n, s, b, g, self.side, self.head, self.nxt, self.eye)
        if self.gpu is not None:
            try:
                self.gpu.step(
                    n, self.side, self.head, self.nxt, self.eye, g, a, self.dirty, self.cfg.eco
                )
            except Exception as exc:
                if self.cfg.backend == "cuda":
                    raise
                self.error = type(exc).__name__
                self.gpu = None
                self.event("cpu", 0)
        if self.gpu is None:
            if not self.cfg.eco:
                (k.inputs_many if self.many else k.inputs)(
                    n, s, a, False, False, self.side, self.head, self.nxt
                )
            (k.see_many if self.many else k.see)(n, self.side, self.head, self.nxt, self.eye, a)
            (k.infer_many if self.many else k.infer)(n, g, a)
        (k.perceive_many if self.many else k.perceive)(n, s, g, a, self.cfg.eco, self.cfg.signals)
        if self.cfg.eco and self.cfg.signals and self.cfg.sender != "all":
            mute = 0 if self.cfg.sender == "red" else 1
            s[:n, SA : SC + 1][b[:n, KIND] == mute] = 0

    def _remove(self, indices):
        n = self.n
        hunters = self.killer[indices]
        kinds = self.b[indices, KIND]
        reds = int(kinds.sum())
        self.pops[0] -= len(indices) - reds
        self.pops[1] -= reds
        self.deaths += len(indices)
        self.kills += int(np.count_nonzero(hunters >= 0))
        hist = self.b[indices, ID] % FAMILY_SIZE
        valid = self.family[hist, 0] == self.b[indices, ID]
        self.family[hist[valid], 6] = self.clock
        for h, i in zip(hunters[-10:], indices[-10:]):
            if h >= 0:
                self.effects.append([self.clock, 2, float(self.s[i, X]), float(self.s[i, Y])])
                self.event("eat", 1, self.b[h, ID], self.b[i, ID])
        # Fill holes from the tail. Never move an agent twice or change its ID.
        self.n = n - len(indices)
        holes = indices[indices < self.n]
        if len(holes):
            tail = np.flatnonzero(~self.dead[self.n : n]) + self.n
            for arr in (self.s, self.b, self.g, self.act):
                arr[holes] = arr[tail]
            self.dirty[holes] = True
            self.dead[holes] = False
        for kind in (0, 1):
            if self.pops[kind] == 0 and np.any(kinds == kind):
                self.event("extinct", kind)

    def _born(self, kind, genome, x, y, angle, energy, parent=-1):
        i = self.n
        self.uid += 1
        self.n += 1
        self.pops[kind] += 1
        self.g[i] = genome
        self.dirty[i] = True
        self.act[i] = 0
        row = self.s[i]
        row.fill(0)
        r = float(genome[RAD])
        row[X] = min(self.side - r, max(r, x))
        row[Y] = min(self.side - r, max(r, y))
        row[A], row[E], row[HP] = angle, energy, 1.0
        child = self.b[i]
        child.fill(0)
        child[ID], child[KIND], child[BORN] = self.uid, kind, self.clock
        if parent >= 0:
            p = self.b[parent]
            p[KIDS] += 1
            child[PARENT], child[ROOT], child[GEN], child[SPEC] = (
                p[ID],
                p[ROOT],
                p[GEN] + 1,
                p[SPEC],
            )
            if genome[NH] > self.g[parent, NH]:
                self.species += 1
                child[SPEC] = self.species
                self.event("branch", kind, self.uid, self.species)
            if child[GEN] > self.maxgen:
                self.maxgen = int(child[GEN])
            self.effects.append([self.clock, kind, float(row[X]), float(row[Y])])
            self.divisions[kind] += 1
            self.births += 1
            if self.cfg.substreams and self.births % STREAM_BLOCK == 0:
                # Explicit stochastic substreams for conditional trajectory sampling.
                # No clock, external observations or population targets enter this draw.
                block = self.births // STREAM_BLOCK
                for number, salt in self.cfg.substreams:
                    if number == block:
                        state = np.random.PCG64([self.cfg.seed, block, salt]).state
                        self.rng.bit_generator.state = state
                        break
        else:
            self.added += 1
            child[ROOT], child[SPEC] = self.uid, kind + 1
        self.family[self.uid % FAMILY_SIZE] = (
            self.uid,
            child[PARENT],
            kind,
            child[SPEC],
            child[GEN],
            self.clock,
            0,
        )
        return i

    def split(self, i):
        kind = int(self.b[i, KIND])
        if self.pops[kind] >= self.limits[kind]:
            return
        genome = self.tb.clone(self.g[i])
        self.tb.mutate(genome, kind, self.cfg.eco, self.cfg.mutation)
        angle = self.rng.uniform(-math.pi, math.pi)
        reach = (self.g[i, RAD] + genome[RAD]) * 0.91
        p = self.s[i]
        p[PROG] = 0.0
        if self.cfg.eco:
            p[E] *= 0.5
            energy = p[E]
        else:
            energy = 86.0 if kind else 100.0
        self._born(
            kind,
            genome,
            p[X] + math.cos(angle) * reach,
            p[Y] + math.sin(angle) * reach,
            angle,
            energy,
            i,
        )

    def split_batch(self, pool):
        first = self.n
        slots = np.subtract(self.limits, self.pops)
        size, branch, generation = self.tb.offspring(
            pool,
            self.s,
            self.b,
            self.g,
            first,
            self.uid,
            self.clock,
            self.cfg.eco,
            float(self.cfg.mutation),
            self.side,
            slots,
            self.species,
            self.family,
        )
        self.n += size
        self.uid += size
        self.births += size
        for kind in (0, 1):
            new = self.limits[kind] - int(slots[kind])
            self.divisions[kind] += new - self.pops[kind]
            self.pops[kind] = new
        self.act[first : self.n] = 0
        self.dirty[first : self.n] = True
        self.maxgen = max(self.maxgen, generation)
        for q in np.flatnonzero(self.b[first : self.n, SPEC] > self.species)[-12:]:
            c = self.b[first + q]
            self.event("branch", c[KIND], c[ID], c[SPEC])
        self.species = branch
        for j in range(max(first, self.n - 60), self.n):
            self.effects.append(
                [self.clock, int(self.b[j, KIND]), float(self.s[j, X]), float(self.s[j, Y])]
            )

    def introduce(self, kind, genome, count=1, reason="import"):
        dna = ev.validate_genome(genome, kind)
        if (
            type(count) is not int
            or not 1 <= count <= 10000
            or count + self.pops[kind] > self.limits[kind]
        ):
            raise ValueError("数量超出剩余容量")
        for _ in range(count):
            x, y = self.rng.uniform(10, self.side - 10, 2)
            angle = self.rng.uniform(-math.pi, math.pi)
            self._born(kind, dna, x, y, angle, 95.0)
        self.event(reason, kind, self.uid, count)
        return self.uid

    def _restore(self):
        for kind, basepop in enumerate((self.cfg.green, self.cfg.red)):
            if self.pops[kind] or not basepop:
                continue
            amount = min(self.limits[kind], 200, max(6, basepop // 5))
            self.introduce(kind, self.elites[kind], amount, "rescue")
            self.rescues += 1

    def step(self):
        n = self.n
        cfg = self.cfg
        s, b, g, a = self.s, self.b, self.g, self.act
        if n and self.clock % DECISION == 0:
            self.decide()
        self.clock += 1
        if n:
            if self.many:
                k.move_many(
                    n,
                    s,
                    b,
                    g,
                    a,
                    self.side,
                    cfg.eco,
                    cfg.light,
                    cfg.metabolism,
                    cfg.fertility,
                    self.xy,
                    self.offset,
                    self.dead,
                    self.killer,
                )
                k.centers(n, self.xy, self.side, self.head, self.nxt)
                if self.gpu and n >= 30000:
                    try:
                        self.gpu.neighbors(
                            n, self.side, self.head, self.nxt, self.xy, self.pairs, self.counts
                        )
                    except Exception as exc:
                        if cfg.backend == "cuda":
                            raise
                        self.error = type(exc).__name__
                        self.gpu = None
                        self.event("cpu", 0)
                        k.broad(n, self.xy, self.side, self.head, self.nxt, self.pairs, self.counts)
                else:
                    k.broad(n, self.xy, self.side, self.head, self.nxt, self.pairs, self.counts)
            else:
                k.move(n, s, b, g, a, self.side, cfg.eco, cfg.light, cfg.metabolism, cfg.fertility)
                k.centers(n, s, self.side, self.head, self.nxt)
            k.contacts(
                n,
                s,
                b,
                g,
                a,
                self.side,
                self.head,
                self.nxt,
                self.offset,
                self.dead,
                self.killer,
                cfg.eco,
                cfg.digestion,
                cfg.fertility * cfg.feeding,
                self.pairs,
                self.xy,
                self.many,
            )
            if self.many:
                k.finish_many(n, s, self.xy, self.side, self.offset, self.counts)
            if self.dead[:n].any():
                gone = np.flatnonzero(self.dead[:n])
                self.fed += int(self.b[gone, FED].sum())
                self._remove(gone)
            if self.clock % 6 == 0 and (
                self.pops[0] < self.limits[0] or self.pops[1] < self.limits[1]
            ):
                size = k.candidates(self.n, s, b, a, self.dead, self.idx, cfg.eco)
                if size:
                    pool = self.idx[:size]
                    if self.pops[0] >= self.limits[0]:
                        pool = pool[b[pool, KIND] == 1]
                    if self.pops[1] >= self.limits[1]:
                        pool = pool[b[pool, KIND] == 0]
                    size = len(pool)
                    # A fair lottery for newly freed slots, independent of array order.
                    if self.pops[0] + size > self.limits[0] or self.pops[1] + size > self.limits[1]:
                        pool = pool[self.rng.permutation(size)]
                    if self.many and size >= 32 and not self.cfg.substreams:
                        self.split_batch(pool)
                    else:
                        for i in pool:
                            self.split(i)
                            if self.pops[0] >= self.limits[0] and self.pops[1] >= self.limits[1]:
                                break
        if self.clock % HZ == 0:
            if cfg.rescue:
                self._restore()
            self.record()

    def run(self, steps):
        for _ in range(steps):
            self.step()
        return self

    def record(self):
        b, s = self.b[: self.n], self.s[: self.n]
        ages, moving, density, speed = [0.0, 0.0], [0.0, 0.0], [0.0, 0.0], [0.0, 0.0]
        for kind in (0, 1):
            if not self.pops[kind]:
                continue
            p = np.flatnonzero(b[:, KIND] == kind)
            ages[kind] = round(float(s[p, AGE].mean()), 2)
            moving[kind] = round(float((s[p, V] > 5).mean()), 4)
            density[kind] = round(float(s[p, CROWD].mean()), 3)
            speed[kind] = round(float(s[p, V].mean()), 2)
            score = b[p, KIDS] * 30 + b[p, FED] * 5 + s[p, AGE]
            best = int(score.argmax())
            if score[best] > self.elite_scores[kind]:
                self.elite_scores[kind] = float(score[best])
                self.elites[kind] = self.g[p[best]]
        branches = len(np.unique(b[:, SPEC]))
        links = round(float(self.g[: self.n, NE].mean()), 3) if self.n else 0.0
        self.history.append(
            [
                self.clock,
                *self.pops,
                *ages,
                self.births,
                self.deaths,
                self.kills,
                self.fed + int(b[:, FED].sum()),
                self.maxgen,
                branches,
                *moving,
                links,
                self.rescues,
                *self.divisions,
                *density,
                *speed,
            ]
        )

    def index(self, uid):
        found = np.flatnonzero(self.b[: self.n, ID] == uid)
        return int(found[0]) if len(found) else -1

    def pedigree(self, uid, limit=14):
        parents = []
        while uid > 0 and len(parents) < limit:
            entry = self.family[uid % FAMILY_SIZE]
            if entry[0] != uid:
                break
            parents.append(entry.tolist())
            uid = int(entry[1])
        return parents

    def inspect(self, uid):
        i = self.index(uid)
        if i < 0:
            return None
        s, b, g, a = self.s[i], self.b[i], self.g[i], self.act[i]
        children = self.b[: self.n][self.b[: self.n, PARENT] == uid, ID]
        return {
            "uid": int(uid),
            "s": s.tolist(),
            "b": b.tolist(),
            "body": g[:BASE].tolist(),
            "edges": ev.links(g).tolist(),
            "nodes": a.tolist(),
            "family": self.pedigree(uid),
            "children": children[-20:].tolist(),
        }

    def export(self, uid):
        i = self.index(uid)
        if i < 0:
            raise ValueError("个体已离开世界")
        return {
            "schema": SCHEMA,
            "kind": int(self.b[i, KIND]),
            "id": int(uid),
            "mode": self.cfg.mode,
            "dna": self.g[i].tolist(),
        }
