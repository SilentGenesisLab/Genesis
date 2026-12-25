import collections
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from genesis import kernels
from genesis.model import Config
from genesis.world import World

cfg = Config(red=9091, green=90909, start="adapted", backend="cuda", seed=314)
w = World(cfg).run(12)
times = collections.Counter()
calls = collections.Counter()


def instrument(f, name):
    def wrapped(*args, **kw):
        t = time.perf_counter()
        res = f(*args, **kw)
        times[name] += time.perf_counter() - t
        calls[name] += 1
        return res

    return wrapped


for name in [
    "move_many",
    "centers",
    "contacts",
    "broad",
    "candidates",
    "eyes_grid",
    "inputs_many",
    "perceive_many",
]:
    setattr(kernels, name, instrument(getattr(kernels, name), name))
for name in ("split", "record", "_remove", "decide"):
    setattr(w, name, instrument(getattr(w, name), name))
w.gpu.step = instrument(w.gpu.step, "GPU")
t = time.perf_counter()
w.run(120)
print("step ms", (time.perf_counter() - t) / 0.12)
for name, elapsed in times.most_common():
    print(name, calls[name], round(elapsed / 0.12, 3), round(elapsed * 1e3 / calls[name], 3))
