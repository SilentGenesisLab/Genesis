"""Check when red organisms cease to be distinguishable in the local video.

Pixel evidence does not give the exact tick of the last death. The counter near
the transition is read visually. The video frame numbers are zero-based.
"""

import csv
from pathlib import Path

import cv2
import numpy as np

BASE = Path(__file__).resolve().parents[1]
COUNTERS = {20429: 51829, 20430: 51864, 20449: 52394}
THRESHOLDS = (25, 32, 42)


def count(mask, area=12):
    sizes = cv2.connectedComponentsWithStats(mask.astype("uint8"))[2][1:, 4]
    return int(np.count_nonzero(sizes >= area))


def check():
    video = next((BASE / "reference").glob("qwrp3lB-jkQ*.mp4"))
    cap = cv2.VideoCapture(str(video))
    assert int(cap.get(3)) == 1108 and int(cap.get(4)) == 720 and abs(cap.get(5) - 30) < 0.01
    cap.set(cv2.CAP_PROP_POS_FRAMES, 18612)
    for _ in range(20390 - 18612):
        assert cap.grab()
    results = []
    for i in range(20390, 20465):
        ok, frame = cap.read()
        assert ok and round(cap.get(cv2.CAP_PROP_POS_FRAMES)) == i + 1
        arena = frame[27:693, 55:721]
        rg = arena[:, :, 2].astype(np.int16) - arena[:, :, 1]
        results.append(
            [
                i,
                COUNTERS.get(i, ""),
                *[count(rg > t) for t in THRESHOLDS],
                count(rg < -25),
                *[count(rg > t, 6) for t in THRESHOLDS],
            ]
        )
    cap.release()
    with (BASE / "reports/end-frames.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "frame",
                "visibleTicks",
                "red25",
                "red32",
                "red42",
                "green25",
                "red25Area6",
                "red32Area6",
                "red42Area6",
            ]
        )
        w.writerows(results)
    for j, thresh in enumerate(THRESHOLDS, start=2):
        last = max(row[0] for row in results if row[j])
        print(
            "R-G >",
            thresh,
            "last detected",
            last,
            "following frames without red",
            results[-1][0] - last,
        )
        assert results[-1][0] - last >= 30
    for i in COUNTERS:
        print(results[i - 20390])


if __name__ == "__main__":
    check()
