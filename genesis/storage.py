"""Local persistence. Atomic snapshots have no pickle or executable payloads."""

import csv
import io
import json
import os
import re
import sqlite3
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np

from .model import (
    BASE,
    DEFAULT,
    FOV,
    HIDDEN,
    HIGH,
    ID,
    INPUTS,
    KIND,
    LOW,
    MAX_LINK,
    NE,
    NH,
    NODES,
    OUT,
)
from .world import COLUMNS, FAMILY_SIZE, SCHEMA, Config, World

SCALARS = (
    "clock",
    "n",
    "uid",
    "births",
    "deaths",
    "kills",
    "fed",
    "rescues",
    "added",
    "maxgen",
    "species",
    "pops",
    "divisions",
    "elite_scores",
)


def snapshot(w):
    meta = {k: getattr(w, k) for k in SCALARS}
    meta.update(
        cfg=asdict(w.cfg),
        schema=SCHEMA,
        rng=w.rng.bit_generator.state,
        history=list(w.history),
        events=list(w.events),
        interventions=list(w.interventions),
        effects=list(w.effects),
    )
    m = min(FAMILY_SIZE, w.uid + 1)
    return {
        "meta": np.frombuffer(json.dumps(meta, separators=(",", ":")).encode(), np.uint8),
        "s": w.s[: w.n].copy(),
        "b": w.b[: w.n].copy(),
        "g": w.g[: w.n].copy(),
        "act": w.act[: w.n].copy(),
        "family": w.family[:m].copy(),
        "elites": w.elites.copy(),
    }


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    try:
        with tmp.open("wb") as f:
            np.savez_compressed(f, **data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def load(path, backend=None):
    with np.load(path, allow_pickle=False) as f:
        meta = json.loads(f["meta"].tobytes())
        if not isinstance(meta, dict) or meta.get("schema") != SCHEMA:
            raise ValueError("存档版本不兼容")
        if backend:
            meta["cfg"]["backend"] = backend
        w = World(Config(**meta["cfg"]), initialize=False)
        for k in SCALARS:
            setattr(w, k, meta[k])
        if (
            any(type(x) is not int or x < 0 for x in (w.n, w.clock, w.uid, w.deaths))
            or not isinstance(w.pops, list)
            or len(w.pops) != 2
            or any(type(x) is not int or not 0 <= x <= cap for x, cap in zip(w.pops, w.limits))
            or not 0 <= w.n <= w.cfg.capacity
            or w.n != sum(w.pops)
            or w.uid - w.deaths != w.n
        ):
            raise ValueError("种群计数异常")
        for name in ("s", "b", "g", "act", "elites", "family"):
            src = f[name]
            dst = getattr(w, name)
            count = (
                2 if name == "elites" else min(w.uid + 1, FAMILY_SIZE) if name == "family" else w.n
            )
            if (
                src.shape != dst[:count].shape
                or not np.isfinite(src).all()
                or src.dtype != dst.dtype
            ):
                raise ValueError("存档数组无效")
            dst[:count] = src
        if (
            (w.b[: w.n, KIND] < 0).any()
            or (w.b[: w.n, KIND] > 1).any()
            or (w.s[: w.n, :2] < 0).any()
            or (w.s[: w.n, :2] >= w.side).any()
        ):
            raise ValueError("非法坐标或种族")
        ids = w.b[: w.n, ID]
        if (
            int(w.b[: w.n, KIND].sum()) != w.pops[1]
            or (ids < 1).any()
            or (ids > w.uid).any()
            or len(np.unique(ids)) != w.n
        ):
            raise ValueError("种群身份记录异常")
        validate_arrays(w)
        rows = meta["history"]
        if not rows or any(
            not isinstance(r, list)
            or len(r) != len(COLUMNS)
            or not all(type(v) in (int, float) and np.isfinite(v) for v in r)
            for r in rows
        ):
            raise ValueError("观测记录异常")
        for field in ("history", "events", "effects"):
            getattr(w, field).extend(meta[field])
        w.interventions.extend(meta.get("interventions", []))
        w.rng.bit_generator.state = meta["rng"]
        return w


def validate_arrays(w):
    """Check bounds before the native kernels read a checkpoint. Limit temporary memory."""
    for start in range(0, w.n, 2048):
        end = min(start + 2048, w.n)
        g = w.g[start:end]
        body = g[:, :NH]
        defaults = DEFAULT[w.b[start:end, KIND]]
        if (
            (body < defaults * LOW - 1e-5).any()
            or (body > defaults * HIGH + 1e-5).any()
            or (g[:, FOV] > np.pi * 2 + 1e-5).any()
            or (g[:, NE] > MAX_LINK).any()
            or (g[:, NE] < 0).any()
            or (g[:, NH] > HIDDEN).any()
            or (g[:, NH] < 0).any()
            or (g[:, NH : NE + 1] % 1 != 0).any()
        ):
            raise ValueError("无效基因")
        z = g[:, BASE:].reshape(-1, MAX_LINK, 3)
        live = np.arange(MAX_LINK)[None, :] < g[:, NE, None]
        u, v, wt = z[:, :, 0], z[:, :, 1], z[:, :, 2]
        upper = INPUTS + g[:, NH, None]
        if (
            (
                (u < 0)
                | (u >= upper)
                | (v < INPUTS)
                | (v >= NODES)
                | ((v >= upper) & (v < OUT))
                | (u >= v)
                | (np.abs(wt) > 6.01)
                | (u % 1 != 0)
                | (v % 1 != 0)
            )
            & live
        ).any() or ((np.diff(v, axis=1) < 0) & live[:, 1:]).any():
            raise ValueError("网络连接无效")


def default_home():
    return Path(
        os.environ.get(
            "GENESIS_HOME",
            Path(os.getenv("LOCALAPPDATA", Path.home() / ".local/share")) / "GenesisLab" / "data",
        )
    )


class Store:
    def __init__(self, path):
        self.root = Path(path)
        self.root.mkdir(exist_ok=True, parents=True)
        self.db = sqlite3.connect(self.root / "observations.sqlite3")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, created REAL, cfg TEXT)"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS series (run INTEGER, step INTEGER, row TEXT, PRIMARY KEY(run,step))"
        )
        self.run_id = None
        self.last = -1

    def begin(self, w):
        with self.db:
            self.run_id = self.db.execute(
                "INSERT INTO runs(created,cfg) VALUES (?,?)",
                (time.time(), json.dumps(asdict(w.cfg))),
            ).lastrowid
        self.last = -1
        self.append(w.history)

    def append(self, rows):
        batch = [(self.run_id, r[0], json.dumps(r)) for r in rows if r[0] > self.last]
        if batch:
            with self.db:
                self.db.executemany("INSERT OR REPLACE INTO series VALUES(?,?,?)", batch)
            self.last = batch[-1][1]

    def populations(self, through):
        """Current run only. Rows are [step, green, red] at one-second intervals."""
        return [
            json.loads(row)[:3]
            for (row,) in self.db.execute(
                "SELECT row FROM series WHERE run=? AND step<=? ORDER BY step",
                (self.run_id, through),
            )
        ]

    def csv(self):
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(COLUMNS)
        for (row,) in self.db.execute(
            "SELECT row FROM series WHERE run=? ORDER BY step", (self.run_id,)
        ):
            writer.writerow(json.loads(row))
        return buf.getvalue().encode("utf-8-sig")

    def path(self, slot):
        if not isinstance(slot, str) or not re.fullmatch("auto|slot[123]|session", slot):
            raise ValueError("存档槽无效")
        return self.root / (slot + ".npz")

    def slots(self):
        return {
            name: round(p.stat().st_mtime * 1000)
            for name in ["auto", "slot1", "slot2", "slot3"]
            if (p := self.path(name)).is_file()
        }

    def close(self):
        self.db.close()
