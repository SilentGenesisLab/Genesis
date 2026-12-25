"""python -m genesis [--headless --seconds 60 --output result]"""

import argparse
import asyncio
import csv
import json
import sys
import time
import webbrowser
from dataclasses import asdict, replace
from pathlib import Path

from .model import HZ, Config
from .presets import video_config
from .storage import default_home, load, save, snapshot
from .world import COLUMNS, World


def parse_args():
    p = argparse.ArgumentParser(description="Genesis • 数字生命实验室")
    p.add_argument("--headless", action="store_true", help="只做实验，输出统计和存档")
    p.add_argument("--output", type=Path, default=Path("artifacts/experiment"))
    p.add_argument("--seconds", type=int, default=120, help="无界面仿真秒数")
    p.add_argument("--seed", type=int)
    p.add_argument(
        "--video",
        nargs="?",
        const="outcome",
        choices=["outcome", "cycles", "trace"],
        help="按参考片估计参数，从零连接启动",
    )
    p.add_argument("--mode", choices=["classic", "eco"], default="classic")
    p.add_argument("--start", choices=["empty", "random", "adapted"], default="empty")
    p.add_argument("--rescue", action="store_true")
    p.add_argument("--backend", choices=["auto", "cpu", "cuda"])
    p.add_argument("--cap-green", type=int)
    p.add_argument("--cap-red", type=int)
    p.add_argument("--green", type=int, default=1000)
    p.add_argument("--red", type=int, default=100)
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--home", type=Path, default=default_home())
    p.add_argument("--load", type=Path, help="无界面模式从指定存档继续")
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--paused", action="store_true")
    p.add_argument("--restore", action="store_true", help="图形界面恢复自动存档")
    p.add_argument("--fresh", action="store_true", help="图形界面开新世界，默认展示已演化存档")
    return p.parse_args()


def experiment(args, cfg):
    w = load(args.load, args.backend) if args.load else World(cfg)
    print(f"{w.backend} | {w.n} agents | {args.seconds}s", flush=True)
    args.output.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    with (args.output / "series.csv").open("w", encoding="utf-8", newline="") as f:
        out = csv.writer(f)
        out.writerow(COLUMNS)
        out.writerow(w.history[-1])
        for j in range(1, args.seconds + 1):
            w.run(HZ)
            out.writerow(w.history[-1])
            if j % 60 == 0:
                f.flush()
                print(j, w.pops, w.maxgen, w.kills, w.rescues, flush=True)
    elapsed = time.perf_counter() - start
    report = {
        "config": asdict(w.cfg),
        "backend": w.backend,
        "seconds": args.seconds,
        "elapsed": elapsed,
        "actualSpeed": args.seconds / elapsed,
        "stats": dict(zip(COLUMNS, w.history[-1])),
    }
    (args.output / "report.json").write_text(json.dumps(report, indent=2), "utf-8")
    save(args.output / "world.npz", snapshot(w))
    print(json.dumps(report), flush=True)


def main():
    args = parse_args()
    cfg = (
        video_config(args.seed, args.backend or "auto", args.rescue, args.video)
        if args.video
        else Config(
            seed=314 if args.seed is None else args.seed,
            green=args.green,
            red=args.red,
            backend=args.backend or "auto",
            mode=args.mode,
            start=args.start,
            rescue=args.rescue,
        )
    )
    if args.cap_green is not None or args.cap_red is not None:
        cfg = replace(
            cfg,
            cap_green=cfg.cap_green if args.cap_green is None else args.cap_green,
            cap_red=cfg.cap_red if args.cap_red is None else args.cap_red,
        )
    if args.seconds < 0:
        raise ValueError("仿真秒数不能为负")
    if args.headless:
        experiment(args, cfg)
        return
    import uvicorn

    from .server import build

    url = "http://127.0.0.1:" + str(args.port)

    def ready():
        print("Genesis • " + url, flush=True)
        if not args.no_browser:
            webbrowser.open(url)

    def stop():
        server.should_exit = True

    app = build(
        args.home,
        cfg if args.fresh or args.video else None,
        args.paused,
        args.restore,
        ready,
        stop,
        None if args.backend == "auto" else args.backend,
    )
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=args.port,
            access_log=False,
            ws="websockets-sansio",
            ws_per_message_deflate=False,
            ws_max_size=8192,
            timeout_graceful_shutdown=5,
        )
    )
    if sys.platform == "win32":
        # Local video seeking cancels HTTP ranges. Selector sockets complete
        # disconnects cleanly even after a browser resets a range on Windows.
        asyncio.run(server.serve(), loop_factory=asyncio.SelectorEventLoop)
    else:
        server.run()


if __name__ == "__main__":
    main()
