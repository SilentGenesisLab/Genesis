"""Measure the two population traces of the video. Requires OpenCV and the local video.

The simulation never reads this CSV. Counts on the charts are normalized separately.
Use area rather than chart height during the initial autoscaling period.
"""

import csv
from itertools import pairwise
from pathlib import Path

import cv2

BASE = Path(__file__).resolve().parents[1]
# Tick counter read from the upper right of the 1 Hz video samples, in order.
TICKS = [
    523,
    1406,
    2288,
    3175,
    4057,
    4947,
    5836,
    6723,
    7612,
    8499,
    9387,
    10276,
    11163,
    12049,
    12933,
    13815,
    14699,
    15581,
    16463,
    17346,
    18205,
    19046,
    19888,
    20723,
    21568,
    22405,
    23238,
    24074,
    24908,
    25746,
    26593,
    27439,
    28276,
    29126,
    29973,
    30818,
    31656,
    32493,
    33329,
    34171,
    35023,
    35860,
    36698,
    37548,
    38393,
    39239,
    40082,
    40928,
    41771,
    42607,
    43443,
    44278,
    45117,
    45958,
    46793,
    47627,
    48462,
    49299,
    50135,
    50978,
    51829,
]


def level(frame, top, channel):
    # Avoid the right border and the chart title. The bright line, not its glow,
    # marks the current value. The active span here is about 74 pixels.
    strip = frame[top : top + 76, 1094:1098, channel].mean(axis=1)
    return max(0, min(1, (74 - int(strip.argmax())) / 73))


def measure():
    video = next((BASE / "reference").glob("qwrp3lB-jkQ*.mp4"))
    cap = cv2.VideoCapture(str(video))
    assert int(cap.get(3)) == 1108 and int(cap.get(4)) == 720 and abs(cap.get(5) - 30) < 0.01
    cap.set(cv2.CAP_PROP_POS_FRAMES, 620 * 30 + 12)
    ok, f = cap.read()
    assert ok
    _b, g, r = cv2.split(f[27:693, 55:721].astype("int16"))

    def components(diff):
        areas = cv2.connectedComponentsWithStats((diff > 32).astype("uint8"))[2][1:, 4]
        return int(sum(areas > 5))

    print("Approximate visible components at 0.57 s", components(g - r), components(r - g))
    rows = [[620 * 30 + 12, 34, 0.3333, round(17 / 150, 4), "opening estimate"]]
    cap.set(cv2.CAP_PROP_POS_FRAMES, 620 * 30 + 29)
    for j, tick in enumerate(TICKS):
        ok, f = cap.read()
        assert ok
        green = level(f, 382, 1)
        red = level(f, 470, 2)
        source = "chart"
        if j < 7:
            # The red graph rescales while it grows. Isolated red components are
            # distinguishable before the first plateau. Close groups may merge.
            arena = f[27:693, 55:721].astype("int16")
            red = min(1, components(arena[:, :, 2] - arena[:, :, 1]) / 150)
            source = "chart + visible red"
        rows.append([620 * 30 + 29 + j * 30, tick, round(green, 4), round(red, 4), source])
        for _ in range(29):
            cap.grab()
    # Read a second set of images in between the samples used during fitting.
    # Only the time coordinate is interpolated. Heights come from new video frames.
    held_out = []
    begin = 620 * 30 + 29 + 15
    cap.set(cv2.CAP_PROP_POS_FRAMES, begin)
    for j, (before, after) in enumerate(pairwise(TICKS)):
        ok, f = cap.read()
        assert ok
        green = level(f, 382, 1)
        red = level(f, 470, 2)
        source = "chart (interpolated tick)"
        if j < 7:
            arena = f[27:693, 55:721].astype("int16")
            red = min(1, components(arena[:, :, 2] - arena[:, :, 1]) / 150)
            source = "chart + visible red (interpolated tick)"
        held_out.append(
            [begin + j * 30, (before + after) / 2, round(green, 4), round(red, 4), source]
        )
        for _ in range(29):
            cap.grab()
    cap.release()
    out = BASE / "artifacts" / "reference-curve.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["videoFrame", "tick", "greenFraction", "redFraction", "source"])
        writer.writerows(rows)
    with (out.parent / "interleaved.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["videoFrame", "tick", "greenFraction", "redFraction", "source"])
        writer.writerows(held_out)
    print("samples", len(rows), "additional frames", len(held_out))


if __name__ == "__main__":
    measure()
