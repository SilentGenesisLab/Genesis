"""Sustained high-count check. Test actual state and the WebSocket frame format."""

import argparse
import json
import struct
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from genesis.model import HZ, ID, KIND, Config
from genesis.server import Engine


def run(count, seconds, backend):
    red = round(count / 11)
    with tempfile.TemporaryDirectory() as tmp:
        e = Engine(
            tmp, Config(green=count - red, red=red, backend=backend, seed=314, start="adapted")
        )
        w = e.world
        try:
            w.run(12)
            samples = []
            for second in range(1, seconds + 1):
                start = time.perf_counter()
                w.run(HZ)
                elapsed = time.perf_counter() - start
                assert np.isfinite(w.s[: w.n]).all() and np.isfinite(w.act[: w.n]).all()
                assert w.n == w.uid - w.deaths == count + w.births - w.deaths == sum(w.pops)
                assert np.bincount(w.b[: w.n, KIND], minlength=2).tolist() == w.pops
                assert (w.s[: w.n, :2] >= 0).all() and (w.s[: w.n, :2] < w.side).all()
                assert len(np.unique(w.b[: w.n, ID])) == w.n
                start = time.perf_counter()
                pkt = e.packet()
                packed = time.perf_counter() - start
                size = struct.unpack_from("<I", pkt)[0]
                assert len(pkt) == 4 + size + w.n * 48
                assert json.loads(pkt[4 : size + 4])["pop"] == w.pops
                ids = np.frombuffer(pkt, np.uint32, offset=size + 4)[11::12]
                assert np.array_equal(ids, w.b[: w.n, ID])
                item = {
                    "second": second,
                    "green": w.pops[0],
                    "red": w.pops[1],
                    "total": w.n,
                    "births": w.births,
                    "deaths": w.deaths,
                    "seconds": elapsed,
                    "packetMs": 1000 * packed,
                }
                samples.append(item)
                if second % 10 == 0:
                    print(item, flush=True)
            e.flush()
            assert len(e.store.csv().splitlines()) == seconds + 2
            return {
                "initial": count,
                "backend": w.backend,
                "device": w.gpu.device if w.gpu else "CPU",
                "warmup": 12,
                "steps": HZ * seconds,
                "relative": seconds / sum(x["seconds"] for x in samples),
                "samples": samples,
            }
        finally:
            e.store.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=100000)
    ap.add_argument("--seconds", type=int, default=60)
    ap.add_argument("--backend", choices=("cuda", "auto", "cpu"), default="cuda")
    ap.add_argument("--output", type=Path, default=Path("artifacts/scale.json"))
    args = ap.parse_args()
    result = run(args.count, args.seconds, args.backend)
    print(result["relative"], flush=True)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(result, indent=2), "utf8")
