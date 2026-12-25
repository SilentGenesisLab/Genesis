"""Paired ablation. Matched worlds start from the same genome bank and positions."""

import csv
import sys
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from genesis.model import HZ, KIND, OUT, SIG, Config
from genesis.world import World


def paired(seed, seconds=30, backend="auto"):
    off, on = worlds = [
        World(
            Config(
                seed=seed,
                mode="eco",
                start="adapted",
                backend=backend,
                signals=enabled,
                fertility=0.1,
            )
        )
        for enabled in (False, True)
    ]
    for name in ("s", "b", "g"):
        assert np.array_equal(getattr(off, name), getattr(on, name))
    from genesis.model import PROG

    for w in worlds:
        w.s[: w.n, PROG] = 0
    # After the first sense/act pass messages have been emitted. Until the next
    # decision, agent coordinates and motor outputs must be identical.
    for w in worlds:
        w.run(4)
    assert np.array_equal(off.s[: off.n, :2], on.s[: on.n, :2])
    assert np.array_equal(off.b[: off.n], on.b[: on.n])
    for w in worlds:
        w.decide()
    changed = np.any(
        np.abs(off.act[: off.n, OUT : OUT + 2] - on.act[: on.n, OUT : OUT + 2]) > 1e-6, axis=1
    )
    current = on.b[: on.n, KIND]
    counts = [int(np.sum(changed & (current == i))) for i in (0, 1)]
    assert 0 < np.max(np.abs(on.act[: on.n, SIG : SIG + 3])) <= 1
    assert np.count_nonzero(off.act[: off.n, SIG : SIG + 3]) == 0
    # Restart to avoid updating recurrent state twice during the diagnostic pass.
    rows = []
    for sender in ("off", "green", "red", "all"):
        enabled = sender != "off"
        w = World(
            Config(
                sender=sender if enabled else "all",
                seed=seed,
                mode="eco",
                start="adapted",
                backend=backend,
                signals=enabled,
                fertility=0.1,
            )
        )
        w.s[: w.n, PROG] = 0
        w.run(HZ * seconds)
        assert w.births == 0 and w.rescues == 0
        rows.append(
            {
                "seed": seed,
                "signals": int(enabled),
                "sender": sender,
                "seconds": seconds,
                "backend": w.backend,
                "green": w.pops[0],
                "red": w.pops[1],
                "kills": w.kills,
                "meanSpeedGreen": w.history[-1][19],
                "meanSpeedRed": w.history[-1][20],
                "onOffChangeGreen": counts[0],
                "onOffChangeRed": counts[1],
                "redAtDecision": int(np.sum(current == 1)),
            }
        )
    return rows


if __name__ == "__main__":
    dst = BASE / "artifacts"
    dst.mkdir(exist_ok=True)
    rows = []
    for seed in (73, 121, 293, 577, 1013, 2113):
        pair = paired(seed)
        rows.extend(pair)
        print(
            seed,
            pair[0]["onOffChangeGreen"],
            pair[0]["onOffChangeRed"],
            [(r["green"], r["red"], r["kills"]) for r in pair],
            flush=True,
        )
    with (dst / "signals.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
