"""One local experiment per server. HTTP controls and pull-based binary frames."""

import asyncio
import json
import mimetypes
import struct
import time
from zipfile import BadZipFile

# On Windows .js may be registered as text/plain in the system registry.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path

import numpy as np
from numba import njit
from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route, WebSocketRoute
from starlette.staticfiles import StaticFiles
from starlette.websockets import WebSocketDisconnect

from .lessons import lesson
from .model import (
    AGE,
    FLASH,
    HZ,
    ID,
    KIND,
    LOOK,
    NEAR,
    RAD,
    SA,
    SB,
    SC,
    SPEC,
    VMAX,
    A,
    Config,
    E,
    V,
    X,
    Y,
)
from .presets import PROFILES
from .storage import SCHEMA, Store, default_home, load, save, snapshot
from .world import World

BASE_DIR = Path(__file__).resolve().parent
SPEEDS = (0.25, 0.5, 1, 2, 5, 10, 15, 20, 50, 100, 1000)


@njit(nogil=True, cache=True)
def pack(n, s, b, g, buf):
    for i in range(n):
        buf[i, 0] = s[i, X]
        buf[i, 1] = s[i, Y]
        buf[i, 2] = s[i, A]
        buf[i, 3] = g[i, RAD] if b[i, KIND] == 0 else -g[i, RAD]
        buf[i, 4] = s[i, V] / g[i, VMAX]
        buf[i, 5] = s[i, LOOK]
        buf[i, 6] = s[i, NEAR]
        buf[i, 7] = max(s[i, FLASH], 1.0 - s[i, AGE] * 2.0)
        buf[i, 8] = b[i, SPEC]
        buf[i, 9] = s[i, E]
        buf[i, 10] = s[i, SA] + s[i, SB] * 0.5 + s[i, SC] * 0.25


class Engine:
    def __init__(self, home, cfg=None, paused=False, restore=False, override=None):
        self.override = override
        self.store = Store(home)
        self.write_lock = asyncio.Lock()
        self.paused = paused
        self.speed = 1.0
        self.actual = 0.0
        self.revision = 0
        self.changes = 0
        self.saving = None
        self.warning = ""
        self.autosave = time.monotonic()
        self.last_save_tick = -1
        self.closing = False
        auto = self.store.path("auto")
        if restore and auto.exists():
            try:
                w = load(auto, self.override)
            except (
                OSError,
                ValueError,
                KeyError,
                RuntimeError,
                BadZipFile,
                EOFError,
                ImportError,
            ) as exc:
                self.warning = "自动存档未载入：" + type(exc).__name__
                w = self.demo(self.override)
        elif cfg is None:
            w = self.demo(self.override)
        else:
            w = World(cfg)
        self.attach(w)

    @staticmethod
    def demo(backend=None):
        return load(BASE_DIR / "colony.npz", backend)

    def attach(self, w):
        self.world = w
        self.buff = np.empty((w.cfg.capacity, 12), np.float32)
        pack(w.n, w.s, w.b, w.g, self.buff)
        self.cache = None
        self.revision += 1
        self.changes += 1
        self.actual = 0.0
        self.autosave = time.monotonic()
        self.last_save_tick = -1
        self.store.begin(w)
        self.origin = time.monotonic()

    def invalidate(self):
        self.changes += 1
        self.last_save_tick = -1
        self.cache = None

    def token(self):
        return f"{self.revision}.{self.world.clock}.{self.changes}.{self.paused}.{self.speed}.{self.warning}"

    def packet(self, uid=0, since=-1, revision=-1):
        w = self.world
        if revision != self.revision:
            since = -1
        if self.cache is None or self.cache[0] != w.clock:
            pack(w.n, w.s, w.b, w.g, self.buff)
            self.buff[: w.n, 11].view(np.uint32)[:] = w.b[: w.n, ID]
            self.cache = (w.clock, self.buff[: w.n].tobytes())
        history = []
        for row in reversed(w.history):
            if row[0] <= since:
                break
            history.append(row)
            if len(history) >= 600:
                break
        detail = w.inspect(uid) if uid else None
        params = {
            "step": w.clock,
            "token": self.token(),
            "pop": w.pops,
            "side": w.side,
            "cap": w.limits,
            "run": self.revision,
            "rate": self.speed,
            "actual": round(self.actual, 2) if not self.paused else 0.0,
            "pause": self.paused,
            "backend": w.backend,
            "device": w.gpu.device if w.gpu else "CPU",
            "fallback": w.error,
            "config": asdict(w.cfg),
            "profiles": {name: asdict(cfg) for name, cfg in PROFILES.items()},
            "gen": w.maxgen,
            "kills": w.kills,
            "births": w.births,
            "deaths": w.deaths,
            "rescues": w.rescues,
            "added": w.added,
            "detail": detail,
            "events": list(w.events)[-12:],
            "interventions": list(w.interventions)[-16:],
            "history": history[::-1],
            "warn": self.warning,
            "effects": [fx for fx in w.effects if w.clock - fx[0] < 24][-60:],
        }
        meta = json.dumps(
            params, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode()
        meta += b" " * (-len(meta) % 4)
        return struct.pack("<I", len(meta)) + meta + self.cache[1]

    def flush(self):
        if self.world.history[-1][0] > self.store.last:
            self.store.append(self.world.history)

    async def persist(self, slot):
        async with self.write_lock:
            return await self._persist(slot)

    async def _persist(self, slot):
        target = self.store.path(slot)
        if self.saving:
            await asyncio.shield(self.saving)
        w = self.world
        tick = w.clock
        changes = self.changes
        data = snapshot(w)
        self.saving = asyncio.create_task(asyncio.to_thread(save, target, data))
        try:
            await asyncio.shield(self.saving)
            if w is self.world and slot == "auto" and changes == self.changes:
                self.last_save_tick = tick
        finally:
            self.saving = None
        return {"tick": tick, "slots": self.store.slots()}

    async def command(self, p):
        cmd = p.get("cmd")
        w = self.world
        if cmd == "pause":
            if type(p.get("value")) is not bool:
                raise ValueError("需要布尔值")
            self.paused = p["value"]
        elif cmd == "step":
            self.paused = True
            w.step()
        elif cmd == "speed":
            val = p.get("value")
            if type(val) not in (float, int) or val not in SPEEDS:
                raise ValueError("无效倍率")
            self.speed = val
        elif cmd == "config":
            w.configure(p["values"])
            self.invalidate()
        elif cmd == "save":
            return await self.persist(p["slot"])
        elif cmd == "slots":
            return {"slots": self.store.slots()}
        elif cmd in ("load", "new", "demo", "crisis"):
            if cmd == "load":
                path = self.store.path(p["slot"])
                if not path.exists():
                    raise ValueError("存档为空")
                other = load(path, self.override)
            elif cmd == "crisis":
                other = load(BASE_DIR / "crisis.npz", self.override)
            elif cmd == "demo":
                other = self.demo(self.override)
            else:
                cfg = Config(**p.get("config", {}))
                if self.override:
                    cfg.backend = self.override
                other = World(cfg)
            self.flush()
            self.attach(other)
            self.speed = 1.0
            self.paused = cmd == "load"
        elif cmd == "import":
            payload = p["individual"]
            if not isinstance(payload, dict) or payload.get("schema") != SCHEMA:
                raise ValueError("不支持此基因版本")
            uid = w.introduce(payload["kind"], payload["dna"], p.get("count", 1))
            self.invalidate()
            return {"uid": uid}
        elif cmd == "elite":
            kind = int(p["kind"])
            if kind not in (0, 1) or w.elite_scores[kind] < 0:
                raise ValueError("暂无该种族的记录")
            uid = w.introduce(kind, w.elites[kind], p.get("count", 1), "elite")
            self.invalidate()
            return {"uid": uid}
        elif cmd == "stop":
            self.paused = True
            await self.persist("auto")
            self.closing = True
        else:
            raise ValueError("未知指令")
        return {"ok": True}

    async def loop(self):
        t = timer = time.monotonic()
        acc = steps = 0
        rev = self.revision
        while not self.closing:
            now = time.monotonic()
            if self.revision != rev:
                rev = self.revision
                t = timer = now
                acc = steps = 0
            if self.paused:
                acc = 0
            else:
                acc = min(
                    acc + max(0.0, min(0.15, now - t)) * HZ * self.speed,
                    max(6, HZ * self.speed * 0.15),
                )
                while acc >= 1:
                    self.world.step()
                    steps += 1
                    acc -= 1
                    if time.monotonic() - now > 0.011:
                        break
            t = now
            if now - timer >= 0.75:
                self.actual = steps / (HZ * (now - timer))
                timer = now
                steps = 0
                self.flush()
            if (
                now - self.autosave > 120.0
                and self.last_save_tick != self.world.clock
                and not self.saving
            ):
                self.autosave = now
                try:
                    await self.persist("auto")
                except OSError:
                    self.warning = "自动保存失败，请检查剩余空间"
            await asyncio.sleep(0.001 if acc >= 1 else 0.004 if not self.paused else 0.025)


def allowed(obj):
    host = obj.headers.get("host", "")
    return host.split(":")[0] in ("localhost", "127.0.0.1", "testserver") and obj.headers.get(
        "origin"
    ) in (None, "http://" + host)


def build(home=None, cfg=None, paused=False, restore=False, ready=None, stop=None, override=None):
    @asynccontextmanager
    async def lifetime(app):
        engine = app.state.engine = Engine(home or default_home(), cfg, paused, restore, override)
        app.state.lock = asyncio.Lock()
        task = asyncio.create_task(engine.loop())

        def report(future):
            if not future.cancelled() and future.exception() is not None:
                import traceback

                traceback.print_exception(future.exception())
                engine.warning = "仿真中断，请保存并重新启动"
                engine.paused = True

        task.add_done_callback(report)
        if ready:
            asyncio.get_running_loop().call_later(0.5, ready)
        try:
            yield
        finally:
            engine.closing = True
            await task
            engine.flush()
            if engine.last_save_tick != engine.world.clock:
                await engine.persist("auto")
            engine.store.close()

    async def command(request):
        if not allowed(request) or not request.headers.get("content-type", "").startswith(
            "application/json"
        ):
            return JSONResponse({"error": "仅限本地页面"}, 403)
        if len(await request.body()) > 65536:
            return JSONResponse({"error": "请求过大"}, 413)
        try:
            async with request.app.state.lock:
                p = await request.json()
                if not isinstance(p, dict):
                    raise TypeError("无效指令")
                result = await request.app.state.engine.command(p)
                if p.get("cmd") == "stop" and stop:
                    asyncio.get_running_loop().call_later(0.35, stop)
                return JSONResponse(result)
        except (
            ValueError,
            KeyError,
            TypeError,
            RuntimeError,
            OSError,
            ImportError,
            BadZipFile,
            EOFError,
            OverflowError,
        ) as e:
            return JSONResponse({"error": str(e)[:160]}, 400)

    async def stream(socket):
        if not allowed(socket):
            await socket.close(1008)
            return
        await socket.accept()
        try:
            while True:
                request = await socket.receive_json()
                if not isinstance(request, dict):
                    await socket.close(1008)
                    return
                engine = socket.app.state.engine
                if engine.paused and request.get("same") == engine.token():
                    await socket.send_bytes(b"")
                    continue
                data = engine.packet(
                    int(request.get("id", 0)),
                    int(request.get("since", -1)),
                    int(request.get("rev", -1)),
                )
                await socket.send_bytes(data)
        except (ValueError, TypeError, OverflowError):
            await socket.close(1008)
        except (WebSocketDisconnect, RuntimeError):
            pass

    async def populations(request):
        if not allowed(request):
            return Response(status_code=403)
        e = request.app.state.engine
        e.flush()
        return JSONResponse(
            {"run": e.revision, "rows": e.store.populations(900 * HZ)},
            headers={"Cache-Control": "no-store"},
        )

    async def export(request):
        if not allowed(request):
            return Response(status_code=403)
        e = request.app.state.engine
        if request.path_params.get("uid") is not None:
            try:
                item = e.world.export(request.path_params["uid"])
                return JSONResponse(
                    item,
                    headers={
                        "Content-Disposition": f'attachment; filename="gene-{item["id"]}.json"'
                    },
                )
            except ValueError:
                return Response(status_code=404)
        e.flush()
        return Response(
            e.store.csv(),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="genesis.csv"'},
        )

    media = {
        "outcome": BASE_DIR.parent / "artifacts" / "Genesis-15x.mp4",
        "cycles": BASE_DIR.parent / "artifacts" / "Genesis-Cycles.mp4",
        "trace": BASE_DIR.parent / "artifacts" / "Genesis-Trace.mp4",
        "reference": BASE_DIR.parent / "reference" / "qwrp3lB-jkQ-BV1o341137mC.mp4",
    }

    async def clip(request):
        if not allowed(request) or request.headers.get("sec-fetch-site") not in (
            None,
            "none",
            "same-origin",
        ):
            return Response(status_code=403)
        available = {
            k: path for k, path in media.items() if path.is_file() and not path.is_symlink()
        }
        key = request.path_params.get("clip")
        if key is None:
            return JSONResponse(list(available))
        if key not in available:
            return Response(status_code=404)
        return FileResponse(
            available[key],
            media_type="video/mp4",
            headers={
                "Cross-Origin-Resource-Policy": "same-origin",
                "Cache-Control": "private, max-age=0",
            },
        )

    async def teaching(request):
        if not allowed(request):
            return Response(status_code=403)
        try:
            topic = request.path_params["topic"]
            level = int(request.query_params.get("level", "1"))
            seed = int(request.query_params.get("seed", "4911")) if topic == "alarm" else 4911
            result = await asyncio.to_thread(lesson, topic, level, seed)
            return JSONResponse(result, headers={"Cache-Control": "private, max-age=1800"})
        except ValueError:
            return JSONResponse({"error": "未知的教学实验或选项"}, 400)

    async def health(request):
        return JSONResponse(
            {"app": "genesis", "version": "1.0.0", "tick": request.app.state.engine.world.clock}
        )

    app = Starlette(
        lifespan=lifetime,
        routes=[
            Route("/api", command, methods=["POST"]),
            Route("/api/health", health),
            Route("/api/lesson/{topic}", teaching),
            Route("/api/clips", clip),
            Route("/api/clips/{clip}", clip),
            Route("/api/populations", populations),
            Route("/api/data.csv", export),
            Route("/api/genome/{uid:int}", export),
            WebSocketRoute("/ws", stream),
            Mount("/reports", StaticFiles(directory=BASE_DIR.parent / "reports")),
            Mount("/", StaticFiles(directory=BASE_DIR.parent / "web", html=True)),
        ],
    )
    return app
