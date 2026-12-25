"""Shared layout. Dense, stable arrays are also the on-disk snapshot ABI."""

import math
from dataclasses import dataclass

import numpy as np

HZ = 60
DT = 1.0 / HZ
DECISION = 4
CELL = 40
RAYS = 24
INPUTS, HIDDEN, OUTPUTS = 32, 16, 7
OUT = INPUTS + HIDDEN
NODES = OUT + OUTPUTS
BIAS, SIG, MEM, ENERGY, DENSITY = 24, 25, 28, 30, 31
TURN, THRUST, ATTACK, DIVIDE, CALL = range(OUT, OUT + 5)

# State: position, heading, speed, energy, division progress, cooldown, fatigue,
# gaze, nearest distance strength, age, damage flash, contact density, memory.
X, Y, A, V, E, PROG, CD, REST, LOOK, NEAR, AGE, FLASH, CROWD, M0, M1, SA, SB, SC, HP = range(19)
NS = 19
ID, KIND, PARENT, ROOT, GEN, EATEN, KIDS, SPEC, BORN, FED = range(10)
NI = 10
# Genome: positive physical parameters, then DAG triplets (src, dst, weight).
RAD, VMAX, RANGE, FOV, BURN, OMEGA, NEED, POWER, ARMOR, MUT, NH, NE = range(12)
BASE, MAX_LINK = 12, 96
NG = BASE + MAX_LINK * 3
BODY = ("半径", "速度上限", "视距", "视角", "代谢", "转向", "分裂阈值", "攻击", "防御", "变异倾向")
# FOV stored in radians. NEED = survival seconds (green) or fed encounters (red).
DEFAULT = np.array(
    [
        [5.1, 81.0, 108.0, math.tau, 1.0, 5.6, 11.0, 1.0, 1.0, 1.0],
        [5.8, 99.0, 198.0, math.pi * 0.29, 1.0, 4.8, 4.0, 1.0, 1.0, 1.0],
    ],
    np.float32,
)
LOW = np.array([0.72, 0.65, 0.65, 0.70, 0.72, 0.72, 0.68, 0.6, 0.6, 0.25], np.float32)
HIGH = np.array([1.4, 1.4, 1.45, 1.42, 1.4, 1.5, 1.45, 1.7, 1.7, 2.0], np.float32)


@dataclass
class Config:
    seed: int = 42
    mode: str = "classic"
    start: str = "empty"
    green: int = 1000
    red: int = 100
    backend: str = "auto"
    rescue: bool = False
    mutation: float = 1.0
    light: float = 1.0
    metabolism: float = 1.0
    digestion: float = 1.5
    fertility: float = 1.0
    signals: bool = True
    sender: str = "all"
    profile: str = ""
    density: float = 1.0
    cap_green: int = 0
    cap_red: int = 0
    feeding: float = 1.0
    substreams: tuple = ()  # Optional (birth block, nonce) pairs for conditioned samples.

    def __post_init__(self):
        if self.mode not in ("classic", "eco") or self.start not in ("empty", "random", "adapted"):
            raise ValueError("未知世界类型或起点")
        if self.backend not in ("auto", "cpu", "cuda"):
            raise ValueError("未知计算设备")
        if not all(type(x) is int for x in (self.green, self.red, self.seed)):
            raise ValueError("种群数和种子必须是整数")
        if min(self.green, self.red) < 0 or not (1 <= self.green + self.red <= 100000):
            raise ValueError("初始数量范围 1–100000")
        for size, cap in ((self.green, self.cap_green), (self.red, self.cap_red)):
            if type(cap) is not int or (cap and not max(1, size) <= cap <= max(750, 10 * size)):
                raise ValueError("容量需覆盖初始种群，使用 0 可自动分配")
        if sum(self.limits) > 600064:
            raise ValueError("总容量过大")
        if not 0 <= self.seed <= 2**32 - 1:
            raise ValueError("种子范围 0–4294967295")
        if not isinstance(self.substreams, (list, tuple)) or len(self.substreams) > 64:
            raise ValueError("随机子流格式错误")
        prev = 0
        for entry in self.substreams:
            if (
                not isinstance(entry, (tuple, list))
                or len(entry) != 2
                or any(type(v) is not int or not 1 <= v <= 2**32 - 1 for v in entry)
                or entry[0] <= prev
            ):
                raise ValueError("随机子流编号或种子无效")
            prev = entry[0]
        self.substreams = tuple(tuple(entry) for entry in self.substreams)
        if self.profile not in ("", "outcome", "cycles", "trace"):
            raise ValueError("未知的实验预设")
        if self.sender not in ("all", "green", "red"):
            raise ValueError("未知的通信发送方")
        if type(self.rescue) is not bool or type(self.signals) is not bool:
            raise ValueError("开关需使用布尔值")
        for key, lo, hi in (
            ("mutation", 0, 4),
            ("light", 0, 3),
            ("metabolism", 0.2, 4),
            ("digestion", 0, 6),
            ("fertility", 0.1, 3),
            ("feeding", 0.1, 3),
            ("density", 0.35, 3),
        ):
            v = getattr(self, key)
            if type(v) not in (float, int) or not lo <= v <= hi:
                raise ValueError(f"{key} 超出范围 {lo}–{hi}")

    @property
    def eco(self):
        return self.mode == "eco"

    @property
    def side(self):
        return CELL * max(8, round(48 * math.sqrt((self.green + self.red) / 1100 / self.density)))

    @property
    def limits(self):
        return (
            self.cap_green or max(64, int(self.green * 1.7)),
            self.cap_red or max(32, self.red * 6),
        )

    @property
    def capacity(self):
        return sum(self.limits)


LIVE = (
    "rescue",
    "mutation",
    "light",
    "metabolism",
    "digestion",
    "fertility",
    "signals",
    "feeding",
    "sender",
)
