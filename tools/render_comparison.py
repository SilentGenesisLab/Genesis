"""Produce a silent, time-aligned local comparison from two video-only recordings.

Requires the source mirror, the separately rendered trace, FFmpeg, OpenCV,
Pillow and Windows system fonts. Neither input is modified.
"""

import argparse
import csv
import json
import math
import os
import subprocess
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parents[1]
FONTS = Path(os.getenv("SystemRoot", r"C:\Windows")) / "Fonts"
W, H = 1920, 1080
WHITE = "#ecf5f8"
DIM = "#a5b8c0"
MINT = "#9ef8bf"
COLORS = ("#79f699", "#ff787b")
AREAS = (36, 974)
VW, VH = 910, 592
TOP = 118
PLOT_TOP, PLOT_BOTTOM = 796, 965


def rows(file):
    with (BASE / "reports" / file).open("r", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


@lru_cache(maxsize=12)
def font(size, kind="msyh"):
    return ImageFont.truetype(
        str(FONTS / (kind + (".ttf" if kind.startswith("consola") else ".ttc"))), size
    )


def bgr(hexcode):
    return tuple(bytes.fromhex(hexcode[1:])[::-1])


def clock(t):
    return f"{int(t) // 60:02d}:{int(t) % 60:02d}"


def bounds(i):
    return AREAS[i] + 60, AREAS[i] + VW - 26


def point(i, t, f):
    l, r = bounds(i)
    return (round(l + (r - l) * t / 900), round(PLOT_BOTTOM - (PLOT_BOTTOM - PLOT_TOP) * f))


def background(ref):
    im = Image.new("RGB", (W, H), "#0c1316")
    d = ImageDraw.Draw(im)

    def txt(x, y, value, size=20, color=DIM, kind="msyh", anchor="lm"):
        d.text((x, y), value, font=font(size, kind), fill=color, anchor=anchor)

    txt(36, 37, "GENESIS", 32, MINT, "consolab")
    txt(193, 36, "数字生命   /   种群演化对照", 27, WHITE, "msyhbd")
    txt(856, 36, "仿真时间", 20, DIM, "msyh", "rm")
    txt(
        1884,
        36,
        "15 倍延时    ·    仿真开局 250 绿 / 17 红    ·    自动回补关闭",
        21,
        DIM,
        "msyh",
        "rm",
    )
    d.line((36, 68, 1884, 68), fill="#304048", width=1)
    txt(36, 94, "参考片", 23, WHITE, "msyhbd")
    txt(137, 95, "Pezzza’s Work   /   公开转载画面", 19)
    txt(974, 94, "Genesis V1.0", 23, WHITE, "msyhbd")
    txt(1163, 95, "轨迹校准   /   空网络起步，随机子流经离线筛选", 19)
    for i, label in enumerate(["生产者", "消费者"]):
        x = AREAS[i]
        txt(x, 755, label, 25, COLORS[i], "msyhbd")
        txt(x + 222, 756, "个", 19)
        d.line((x + 522, 754, x + 565, 754), fill=COLORS[i], width=3)
        txt(x + 576, 755, "仿真实测", 18)
        for j in range(5):
            d.line((x + 688 + j * 10, 754, x + 694 + j * 10, 754), fill="#c3d1d6", width=2)
        txt(x + 749, 755, "参考片估计", 18)
        l, r = bounds(i)
        for f in [0, 0.5, 1]:
            y = point(i, 0, f)[1]
            d.line((l, y, r, y), "#28383f")
            txt(l - 11, y, f"{int(100 * f)}%", 18, DIM, "consola", "rm")
        for t in range(0, 901, 150):
            px = point(i, t, 0)[0]
            txt(px, 989, clock(t), 18, DIM, "consola", "mm")
        # The dotted line uses the measured observations only. Stop at the last point.
        pts = np.array([point(i, r[0], r[i + 1]) for r in ref], float)
        dist = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
        for length in np.arange(0, dist[-1], 12):
            end = min(length + 7, dist[-1])
            lengths = np.r_[length, dist[(dist > length) & (dist < end)], end]
            x, y = (np.interp(lengths, dist, pts[:, j]) for j in (0, 1))
            d.line(list(zip(x, y)), "#c8d4da", 2)
    d.line((36, 1014, 1884, 1014), fill="#304048")
    txt(36, 1048, "纵轴为各自种群占容量的比例。参考片按计步器对齐，末段淡出前定格。", 19)
    txt(1200, 1047, "最高代数", 19)
    txt(1445, 1047, "累计出生", 19)
    txt(1700, 1047, "累计捕食", 19)
    return cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)


@lru_cache(maxsize=72)
def glyph(text, size, color):
    f = font(size, "consolab")
    im = Image.new("RGB", (math.ceil(f.getlength(text)) + 6, round(size * 1.45)), "#0c1316")
    d = ImageDraw.Draw(im)
    d.text((2, im.height / 2), text, font=f, fill=color, anchor="lm")
    return cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)


def put(frame, x, y, text, size, color, align="right"):
    a = glyph(text, size, color)
    h, w = a.shape[:2]
    x = x - (w if align == "right" else w // 2)
    y -= h // 2
    frame[y : y + h, x : x + w] = a


def data():
    raw = rows("reference-curve.csv")
    series = rows("trace.csv")
    conf = json.loads((BASE / "genesis/video.json").read_text("utf8"))["trace"]
    caps = [conf["cap_green"], conf["cap_red"]]
    ref = [[float(r["tick"]) / 60, float(r["greenFraction"]), float(r["redFraction"])] for r in raw]
    frames = [int(r["videoFrame"]) for r in raw]
    ts = [s[0] for s in ref]
    pace = (frames[-1] - frames[-2]) / (ts[-1] - ts[-2])
    mapping = np.interp(
        np.arange(1800) / 2, ts + [900], frames + [frames[-1] + (900 - ts[-1]) * pace]
    )
    mapping = np.minimum(np.round(mapping).astype(int), 20467)
    assert mapping[0] == 18612 and np.all(np.diff(mapping) >= 0)
    assert abs(mapping[900] / 30 - 651.4478) <= 1 / 30
    assert len(series) == 901 and all(int(r["step"]) == 60 * i for i, r in enumerate(series))
    paths = []
    for i, key in enumerate(("green", "red")):
        paths.append(
            np.array([point(i, t, int(r[key]) / caps[i]) for t, r in enumerate(series)], np.int32)
        )
    return mapping, series, paths, background(ref)


def overlay(base, reference, trace, paths, t, s):
    pic = base.copy()
    for x, img in zip(AREAS, [reference, trace]):
        pic[TOP : TOP + VH, x : x + VW] = cv2.resize(img, (VW, VH), interpolation=cv2.INTER_AREA)
    put(pic, 960, 36, clock(t), 40, WHITE, "center")
    for i, key in enumerate(("green", "red")):
        color = bgr(COLORS[i])
        put(pic, AREAS[i] + 210, 755, s[key], 31, COLORS[i])
        curve = paths[i][: t + 1]
        x, y = curve[-1]
        cv2.line(pic, (x, PLOT_TOP), (x, PLOT_BOTTOM), (94, 107, 115), 1, cv2.LINE_AA)
        cv2.polylines(pic, [curve], False, color, 2, cv2.LINE_AA)
        cv2.circle(pic, (x, y), 5, color, -1, cv2.LINE_AA)
    for x, key in zip((1360, 1630, 1884), ("generation", "births", "kills")):
        put(pic, x, 1047, format(int(s[key]), ","), 24, WHITE)
    return pic


def render(dest, preview=None):
    files = (
        next((BASE / "reference").glob("qwrp3lB-jkQ*.mp4")),
        BASE / "artifacts/Genesis-Trace.mp4",
    )
    if dest.resolve() in {f.resolve() for f in files}:
        raise ValueError("Choose an output different from either input.")
    if (BASE / "artifacts/trace.csv").read_bytes() != (BASE / "reports/trace.csv").read_bytes():
        raise ValueError("Render the current calibrated sample before comparison.")
    mapping, series, paths, board = data()
    dest.parent.mkdir(parents=True, exist_ok=True)
    ref, sim = (cv2.VideoCapture(str(f)) for f in files)
    assert all(c.isOpened() and abs(c.get(5) - 30) < 0.01 for c in (ref, sim))
    assert int(sim.get(7)) == 1800 and int(sim.get(3)) == 1440 and int(sim.get(4)) == 936
    begin = 0 if preview is None else preview
    first = int(mapping[begin])
    ref.set(cv2.CAP_PROP_POS_FRAMES, first)
    sim.set(cv2.CAP_PROP_POS_FRAMES, begin)
    here = first - 1
    proc = None
    tmp = dest.with_suffix(".part.mp4")
    try:
        if preview is None:
            proc = subprocess.Popen(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-loglevel",
                    "error",
                    "-y",
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "bgr24",
                    "-video_size",
                    f"{W}x{H}",
                    "-framerate",
                    "30",
                    "-i",
                    "pipe:0",
                    "-an",
                    "-c:v",
                    "libx264",
                    "-threads",
                    "6",
                    "-preset",
                    "fast",
                    "-crf",
                    "16",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    str(tmp),
                ],
                stdin=subprocess.PIPE,
            )
        left = None
        for j in range(begin, 1800):
            while here < mapping[j]:
                good, left = ref.read()
                assert good
                here += 1
            good, right = sim.read()
            assert good and left is not None
            t = j // 2
            result = overlay(board, left, right, paths, t, series[t])
            if proc is None:
                assert dest.suffix.lower() in (".jpg", ".png")
                assert cv2.imwrite(str(dest), result, [cv2.IMWRITE_JPEG_QUALITY, 95])
                return
            proc.stdin.write(memoryview(result))
            if j % 300 == 0:
                print("Rendered to", clock(t), flush=True)
    finally:
        ref.release()
        sim.release()
        if proc is not None:
            proc.stdin.close()
            if proc.wait(timeout=120):
                raise RuntimeError("Encoding failed")
    info = json.loads(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(tmp)]
        )
    )["streams"]
    assert len(info) == 1 and info[0]["codec_name"] == "h264" and int(info[0]["nb_frames"]) == 1800
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-xerror",
            "-threads",
            "4",
            "-i",
            str(tmp),
            "-f",
            "null",
            "-",
        ],
        check=True,
    )
    tmp.replace(dest)
    print("Verified", dest, dest.stat().st_size, "bytes", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, default=BASE / "artifacts/Genesis-Compare.mp4")
    p.add_argument("--preview", type=int, help="Render a single frame 0-1799 to a JPG or PNG")
    args = p.parse_args()
    if args.preview is not None and not 0 <= args.preview < 1800:
        p.error("Frame out of range")
    render(args.output, args.preview)
