"""Fixed initial conditions only. No reference curves or time-dependent instructions."""

import json
from dataclasses import replace
from pathlib import Path

from .model import Config

DATA = json.loads(Path(__file__).with_name("video.json").read_text("utf-8"))
PROFILES = {key: Config(profile=key, **fields) for key, fields in DATA.items()}


def video_config(seed=None, backend="auto", rescue=False, profile="outcome"):
    base = PROFILES[profile]
    return replace(base, seed=base.seed if seed is None else seed, backend=backend, rescue=rescue)
