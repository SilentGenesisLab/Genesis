"""Verify silent local renders and the reference mirror. Decode through the last frame."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
spec = {
    "reference/qwrp3lB-jkQ-BV1o341137mC.mp4": (1108, 720, None),
    "artifacts/Genesis-Demo.mp4": (1440, 900, 930),
    "artifacts/Genesis-15x.mp4": (1440, 900, 1800),
    "artifacts/Genesis-Cycles.mp4": (1440, 900, 1800),
    "artifacts/Genesis-Trace.mp4": (1440, 936, 1800),
}


def verify(name, size, path=None):
    p = path or BASE / name
    info = json.loads(
        subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(p)])
    )
    streams = info["streams"]
    assert len(streams) == 1
    v = streams[0]
    assert (
        v["codec_type"] == "video" and v["codec_name"] == "h264" and v["avg_frame_rate"] == "30/1"
    )
    w, h, n = size
    assert (v["width"], v["height"]) == (w, h)
    progress = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-nostdin",
            "-threads",
            "4",
            "-i",
            str(p),
            "-an",
            "-nostats",
            "-progress",
            "pipe:1",
            "-fps_mode",
            "passthrough",
            "-f",
            "null",
            "-",
        ],
        text=True,
    )
    # Fragmented DASH input need not have nb_frames. Read the decoder's count.
    decoded = dict(line.split("=", 1) for line in progress.splitlines() if "=" in line)
    assert decoded["progress"] == "end"
    frames = int(decoded["frame"])
    if "nb_frames" in v:
        assert frames == int(v["nb_frames"])
    assert abs(frames / 30 - float(v["duration"])) < 0.04
    if n is not None:
        assert frames == n
    else:
        assert abs(float(v["duration"]) - 734.466) < 0.1
    with p.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    print(name, frames, "fully decoded", flush=True)
    return {
        "file": name,
        "format": "H.264",
        "width": w,
        "height": h,
        "fps": 30,
        "frames": frames,
        "seconds": float(v["duration"]),
        "audio": False,
        "bytes": p.stat().st_size,
        "sha256": digest,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--comparison", type=Path, help="Also decode a separate split-screen video")
    opt = parser.parse_args()
    results = [verify(f, expected) for f, expected in spec.items()]
    if opt.comparison:
        results.append(verify(opt.comparison.name, (1920, 1080, 1800), opt.comparison))
    (BASE / "reports/media.json").write_text(json.dumps(results, indent=2), "utf8")
