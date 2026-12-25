"""Assemble and test an isolated x64 Windows CPU bundle from a uv standalone Python."""

import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

from package import BASE, package

PYTHON_FILES = (
    "LICENSE.txt",
    "python.exe",
    "python3.dll",
    "python312.dll",
    "vcruntime140.dll",
    "vcruntime140_1.dll",
    "BUILD",
)
PTH = b".\r\nDLLs\r\nLib\r\nLib\\site-packages\r\n..\r\nimport site\r\n"


def include(path, folder):
    rel = path.relative_to(folder)
    return (
        not path.is_symlink()
        and path.is_file()
        and not {"__pycache__", ".git", "Scripts", "bin"} & set(rel.parts)
        and path.suffix not in (".pyc", ".pyo")
        and path.name not in ("direct_url.json", "uv_cache.json", ".env")
    )


def verify_service(folder, env):
    """Check both a fresh run and a restored run without a system Python or uv."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    local = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def read(path, data=None):
        req = urllib.request.Request(base + path)
        if data is not None:
            req.data = json.dumps(data).encode()
            req.add_header("Content-Type", "application/json")
        with local.open(req, timeout=45) as res:
            return res.read()

    for tick in (0, 1):
        args = ["cmd.exe", "/d", "/c", "Start.cmd", "-NoBrowser", "-Paused", "-Port", str(port)]
        if tick == 0:
            args.append("-Trace")
        proc = subprocess.Popen(
            args,
            creationflags=subprocess.CREATE_NO_WINDOW,
            cwd=folder,
            env=env,
            stdin=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 120
            while True:
                if proc.poll() is not None:
                    raise RuntimeError(f"Launcher quit early, exit code {proc.returncode}")
                try:
                    status = json.loads(read("/api/health"))
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Portable server did not start")
                    time.sleep(0.2)
            assert status == {"app": "genesis", "version": "1.0.0", "tick": tick}
            assert b"compareRun" in read("/") and b"refreshAlignment" in read("/alignment.js")
            assert json.loads(read("/api/clips")) == []
            assert json.loads(read("/api/populations"))["rows"] == [[0, 250, 17]]
            assert json.loads(read("/api/lesson/vision"))["topic"] == "vision"
            assert b"openSample" in read("/reports/alignment.html")
            if tick == 0:
                assert json.loads(read("/api", {"cmd": "step"}))["ok"]
            assert json.loads(read("/api/health"))["tick"] == 1
        finally:
            if proc.poll() is None:
                try:
                    read("/api", {"cmd": "stop"})
                except OSError:
                    pass
            assert proc.wait(timeout=30) == 0
        assert (Path(env["GENESIS_HOME"]) / "auto.npz").is_file()
    print(
        "Start.cmd offline launch, local service, save, restore and clean exit passed", flush=True
    )


def assemble(options):
    assert os.name == "nt" and sys.version_info[:2] == (3, 12) and sys.maxsize > 2**32
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("uv is required to build the portable package.")
    base = Path(sys.base_prefix).resolve()
    if not (base / "BUILD").is_file():
        raise RuntimeError("Build with a clean uv standalone Python 3.12 installation.")
    dest = options.output
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="Genesis-Windows-") as temp:
        work = Path(temp)
        deps = work / "deps"
        command = [
            uv,
            "pip",
            "install",
            "--python",
            sys.executable,
            "--target",
            str(deps),
            "--link-mode",
            "copy",
            "--no-config",
            "-r",
            str(BASE / "requirements.txt"),
        ]
        if options.offline:
            command.append("--offline")
        subprocess.run(command, check=True)
        source = work / "source.zip"
        package(source, True)
        archive = work / "release.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
            with zipfile.ZipFile(source) as src:
                for item in src.infolist():
                    z.writestr(item, src.read(item))
            prefix = "Genesis/_runtime/"
            z.writestr(prefix + "python312._pth", PTH)
            for f in PYTHON_FILES:
                z.write(base / f, prefix + f)
            for name in ("Lib", "DLLs"):
                for path in sorted((base / name).rglob("*")):
                    rel = path.relative_to(base)
                    if "site-packages" not in rel.parts and include(path, base):
                        z.write(path, prefix + rel.as_posix())
            for path in sorted(deps.rglob("*")):
                if include(path, deps):
                    z.write(path, prefix + "Lib/site-packages/" + path.relative_to(deps).as_posix())
            z.writestr(
                "Genesis/离线运行.txt",
                "完整解压到本机，双击 Start.cmd 启动。内含 Windows x64 CPU 运行环境，无需联网安装 Python 或依赖。首次编译需要一点时间。存档路径和操作方式见 README.md。",
            )
        folder = work / "中文 空格" / "Genesis"
        with zipfile.ZipFile(archive) as z:
            assert z.testzip() is None
            assert len(z.namelist()) == len(set(z.namelist()))
            z.extractall(folder.parent)
        env = dict(os.environ)
        env.update(
            LOCALAPPDATA=str(work / "local"),
            GENESIS_HOME=str(work / "data"),
            NUMBA_CACHE_DIR=str(work / "cache"),
        )
        env["PATH"] = os.pathsep.join(
            [
                str(Path(os.environ["SystemRoot"]) / d)
                for d in ["System32", "System32/WindowsPowerShell/v1.0", ""]
            ]
        )
        sp = {
            "cwd": folder,
            "env": env,
            "creationflags": subprocess.CREATE_NO_WINDOW,
            "timeout": 180,
        }
        exe = folder / "_runtime/python.exe"
        probe = "import json,sys, pathlib; root=pathlib.Path.cwd(); assert sys.flags.isolated and all(pathlib.Path(p).is_relative_to(root) for p in sys.path);print(json.dumps(sys.path))"
        subprocess.run([str(exe), "-B", "-X", "utf8", "-c", probe], check=True, **sp)
        subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(folder / "launch.ps1"),
                "-Check",
            ],
            check=True,
            **sp,
        )
        subprocess.run(
            [
                str(exe),
                "-B",
                "-X",
                "utf8",
                "-m",
                "genesis",
                "--headless",
                "--backend",
                "cpu",
                "--video",
                "trace",
                "--seconds",
                "11",
                "--output",
                str(work / "trial"),
            ],
            check=True,
            **sp,
        )
        report = json.loads((work / "trial/report.json").read_text("utf8"))
        assert report["backend"] == "CPU" and report["stats"]["step"] == 660
        with (
            (work / "trial/series.csv").open(encoding="utf-8-sig") as a,
            (folder / "reports/trace.csv").open(encoding="utf-8-sig") as b,
        ):
            assert list(a) == list(b)[:13]
        verify_service(folder, env)
        shutil.copyfile(archive, dest)
    print("Windows bundle verified", dest, dest.stat().st_size, "bytes", flush=True)
    print("SHA256", hashlib.sha256(dest.read_bytes()).hexdigest())


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--offline", action="store_true", help="Use only previously cached wheels")
    p.add_argument("--output", type=Path, default=BASE / "Genesis-Windows-x64.zip")
    assemble(p.parse_args())
