"""Optional CUDA accelerator. No import or driver requirement for CPU worlds."""

from pathlib import Path

import numpy as np

from .model import BASE, CELL, INPUTS, NE, NG, NODES, RAYS


class Accelerator:
    def __init__(self, capacity, tiles):
        import cupy as cp

        self.cp = cp
        self.device = cp.cuda.runtime.getDeviceProperties(0)["name"].decode()
        code = Path(__file__).with_suffix(".cu").read_text("utf-8")
        macros = {
            "CELL": CELL,
            "RAYS": RAYS,
            "NG": NG,
            "BASE": BASE,
            "NODES": NODES,
            "NE": NE,
            "INPUTS": INPUTS,
        }
        code = "".join(f"#define {k} {v}\n" for k, v in macros.items()) + code
        self.raycast = cp.RawKernel(code, "raycast", options=("--fmad=false",))
        self.network = cp.RawKernel(code, "network", options=("--fmad=false",))
        self.broad = cp.RawKernel(code, "broad", options=("--fmad=false",))
        self.broad.compile()
        self.raycast.compile()
        self.network.compile()
        self.head = cp.empty(tiles, cp.int32)
        self.nxt = cp.empty(capacity * 4, cp.int32)
        self.eye = cp.empty((capacity, 7), cp.float32)
        self.g = cp.empty((capacity, NG), cp.float32)
        self.act = cp.empty((capacity, NODES), cp.float32)
        self.xy = cp.empty((capacity, 3), cp.float32)
        self.packed = cp.empty((capacity, 9), cp.int32)
        self.counts = cp.empty(capacity, cp.int32)
        self.initial = True

    def neighbors(self, n, side, head, nxt, xy, packed, counts):
        self.head.set(head)
        self.nxt[:n].set(nxt[:n])
        self.xy[:n].set(xy[:n])
        self.broad(
            ((n + 127) // 128,),
            (128,),
            (
                np.int32(n),
                np.int32(side // CELL),
                self.head,
                self.nxt,
                self.xy,
                self.packed,
                self.counts,
            ),
        )
        self.packed[:n].get(out=packed[:n])
        self.counts[:n].get(out=counts[:n])

    def step(self, n, side, head, nxt, eye, g, act, dirty, eco):
        if not n:
            return
        self.head.set(head)
        self.nxt[: 4 * n].set(nxt[: 4 * n])
        self.eye[:n].set(eye[:n])
        if eco:
            self.act[:n].set(act[:n])
        changed = np.flatnonzero(dirty[:n])
        if self.initial or len(changed) > n // 3 or (n < 5000 and len(changed) > 0):
            self.g[:n].set(g[:n])
            self.initial = False
        elif len(changed):
            self.g[self.cp.asarray(changed)] = self.cp.asarray(g[changed])
        dirty[:n] = False
        self.raycast(
            ((n * RAYS + 127) // 128,),
            (128,),
            (np.int32(n), np.int32(side // CELL), self.head, self.nxt, self.eye, self.act),
        )
        self.network(((n + 127) // 128,), (128,), (np.int32(n), self.g, self.act, np.int32(eco)))
        self.act[:n].get(out=act[:n])
