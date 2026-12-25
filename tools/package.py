"""Make the self-contained source release. Never include the video or local storage."""

import argparse
import hashlib
import re
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
FILES = (
    ".gitignore",
    "README.md",
    "Start.cmd",
    "launch.ps1",
    "pyproject.toml",
    "requirements.txt",
    "requirements-gpu.txt",
    "requirements-test.txt",
    "genesis/*.py",
    "genesis/bank.json",
    "genesis/alarm.json",
    "genesis/video.json",
    "genesis/cuda.cu",
    "genesis/colony.npz",
    "genesis/crisis.npz",
    "web/*.js",
    "web/*.css",
    "web/*.html",
    "web/mark.svg",
    "tests/*.py",
    "tools/*.py",
    "tools/*.html",
    "reports/*.md",
    "reports/*.csv",
    "reports/*.json",
    "reports/*.html",
    "reports/preview.jpg",
)


def package(dest, check):
    selected = sorted({path for pattern in FILES for path in BASE.glob(pattern)})
    names = {path.relative_to(BASE).as_posix() for path in selected}
    must = {
        "genesis/colony.npz",
        "genesis/crisis.npz",
        "genesis/video.json",
        "genesis/cuda.cu",
        "web/index.html",
        "web/alignment.js",
        "web/lessons.html",
        "web/lessons.js",
        "web/lessons.css",
        "genesis/alarm.json",
        "Start.cmd",
        "launch.ps1",
    }
    if check:
        must.update(
            {
                "README.md",
                "reports/experiments.html",
                "reports/alignment.html",
                "reports/video.csv",
                "reports/cycles.csv",
                "reports/trace.csv",
                "reports/conditioned.json",
                "reports/interleaved.csv",
                "reports/endurance.csv",
                "reports/alarm.csv",
                "reports/alarm-training.csv",
                "reports/sampling.csv",
                "reports/media.json",
                "reports/end-frames.csv",
                "reports/first-trace.csv",
                "reports/first-trace.json",
                "reports/验证记录.md",
                "reports/preview.jpg",
                "reports/calibration-grid.json",
            }
        )
    assert not (must - names), f"Missing files: {must - names}"
    assert not any(n.startswith(("artifacts/", "reference/")) for n in names)
    dest.parent.mkdir(exist_ok=True, parents=True)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=8) as archive:
        for path in selected:
            assert path.is_file() and not path.is_symlink()
            raw = path.read_bytes()
            if re.search(rb"(?:gh[oap]_|sk_live_|whsec_|ghp_|github_pat_)[A-Za-z0-9_-]{12,}", raw):
                raise ValueError("Unexpected credential-like data in " + path.name)
            rel = path.relative_to(BASE).as_posix()
            if path.suffix.lower() in (".cmd", ".ps1"):
                raw = raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            item = zipfile.ZipInfo("Genesis/" + rel, date_time=(2026, 12, 25, 0, 0, 0))
            item.external_attr = 0o100644 << 16
            item.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(item, raw)
    with zipfile.ZipFile(dest, "r") as archive:
        assert archive.testzip() is None
        assert len(archive.namelist()) == len(names)
    print(dest, len(names), "files", dest.stat().st_size, "bytes")
    print("SHA256", hashlib.sha256(dest.read_bytes()).hexdigest())


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, default=BASE / "Genesis-V1.0.zip")
    p.add_argument("--smoke", action="store_true")
    opt = p.parse_args()
    package(opt.output, not opt.smoke)
