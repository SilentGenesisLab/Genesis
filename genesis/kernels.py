"""Hot loops. Reading a frozen spatial index keeps sensory decisions simultaneous."""

import math

from numba import njit, prange

from .model import (
    AGE,
    ARMOR,
    ATTACK,
    BASE,
    BIAS,
    BURN,
    CALL,
    CD,
    CELL,
    CROWD,
    DENSITY,
    DIVIDE,
    DT,
    EATEN,
    ENERGY,
    FED,
    FLASH,
    FOV,
    HP,
    INPUTS,
    KIND,
    LOOK,
    M0,
    M1,
    MEM,
    NE,
    NEAR,
    NEED,
    NH,
    NODES,
    OMEGA,
    POWER,
    PROG,
    RAD,
    RANGE,
    RAYS,
    REST,
    SA,
    SIG,
    THRUST,
    TURN,
    VMAX,
    A,
    E,
    V,
    X,
    Y,
)


@njit(cache=True, nogil=True)
def eyes_grid(n, s, b, g, side, head, nxt, eye):
    # Insert each circle into every grid tile touched by its bounding box.
    # Diameter is bounded below CELL, so four slots suffice per animal.
    head.fill(-1)
    cols = side // CELL
    for i in range(n):
        x, y, r = s[i, X], s[i, Y], g[i, RAD]
        f = g[i, FOV]
        step = f / (RAYS if f > 6.28 else RAYS - 1)
        eye[i, 0] = x
        eye[i, 1] = y
        eye[i, 2] = r
        eye[i, 3] = s[i, A] - step * (RAYS - 1) * 0.5
        eye[i, 4] = step
        eye[i, 5] = g[i, RANGE]
        eye[i, 6] = b[i, KIND]
        v = i * 4
        for cy in range(max(0, int((y - r) / CELL)), min(cols, int((y + r) / CELL) + 1)):
            for cx in range(max(0, int((x - r) / CELL)), min(cols, int((x + r) / CELL) + 1)):
                k = cy * cols + cx
                nxt[v] = head[k]
                head[k] = v
                v += 1


@njit(cache=True, nogil=True)
def _see_one(i, side, head, nxt, eye, act, cols, mask=-1):
    x, y, a, inc, reach, kind = eye[i, 0], eye[i, 1], eye[i, 3], eye[i, 4], eye[i, 5], eye[i, 6]
    for r in range(RAYS):
        if not (mask & (1 << r)):
            act[i, r] = 0.0
            continue
        t = a + inc * r
        dx, dy = math.cos(t), math.sin(t)
        cx, cy = int(x / CELL), int(y / CELL)
        sx, sy = (1 if dx > 0 else -1), (1 if dy > 0 else -1)
        ix, iy = 1.0 / max(abs(dx), 1.0e-12), 1.0 / max(abs(dy), 1.0e-12)
        tx = (CELL * (cx + (sx > 0)) - x) * sx * ix
        ty = (CELL * (cy + (sy > 0)) - y) * sy * iy
        best, sign = float(reach), 0.0
        while 0 <= cx < cols and 0 <= cy < cols:
            u = head[cy * cols + cx]
            while u >= 0:
                j = u // 4
                u = nxt[u]
                if i == j:
                    continue
                xx, yy = eye[j, 0] - x, eye[j, 1] - y
                front = xx * dx + yy * dy
                if front <= 0:
                    continue
                offset = xx * dy - yy * dx
                disc = eye[j, 2] * eye[j, 2] - offset * offset
                if disc < 0:
                    continue
                d = max(0.0, front - math.sqrt(disc))
                if d < best:
                    best = d
                    sign = 1.0 if kind != eye[j, 6] else -1.0
            if min(tx, ty) >= best:
                break
            if tx < ty:
                cx += sx
                tx += CELL * ix
            else:
                cy += sy
                ty += CELL * iy
        act[i, r] = sign * (1.0 - best / reach)


@njit(nogil=True, cache=True)
def see_linked(n, side, head, nxt, eye, act, g):
    """Offline screening only. Omit rays disconnected from every neuron."""
    cols = side // CELL
    for i in range(n):
        mask = 0
        for j in range(BASE, BASE + int(g[i, NE]) * 3, 3):
            src = int(g[i, j])
            if src < RAYS:
                mask |= 1 << src
        _see_one(i, side, head, nxt, eye, act, cols, mask)


@njit(nogil=True, cache=True)
def see(n, side, head, nxt, eye, act):
    """Amanatides-Woo traversal plus exact nearest ray/disk intersection."""
    cols = side // CELL
    for i in range(n):
        _see_one(i, side, head, nxt, eye, act, cols)


@njit(nogil=True, parallel=True, cache=True)
def see_many(n, side, head, nxt, eye, act):
    """Amanatides-Woo traversal plus exact nearest ray/disk intersection."""
    cols = side // CELL
    for i in prange(n):
        _see_one(i, side, head, nxt, eye, act, cols)


@njit(cache=True, nogil=True)
def _infer_one(i, g, act):
    for j in range(INPUTS, NODES):
        act[i, j] = 0.0
    prev = 0
    for k in range(BASE, BASE + 3 * int(g[i, NE]), 3):
        src, dst = int(g[i, k]), int(g[i, k + 1])
        if prev and dst != prev:
            act[i, prev] = math.tanh(act[i, prev])
        act[i, dst] += act[i, src] * g[i, k + 2]
        prev = dst
    if prev:
        act[i, prev] = math.tanh(act[i, prev])


@njit(nogil=True, cache=True)
def infer(n, g, act):
    for i in range(n):
        _infer_one(i, g, act)


@njit(nogil=True, parallel=True, cache=True)
def infer_many(n, g, act):
    for i in prange(n):
        _infer_one(i, g, act)


@njit(cache=True, nogil=True)
def _inputs_one(i, s, act, eco, signals, side, head, nxt, cols):
    act[i, BIAS] = 1.0
    for j in range(SIG, INPUTS):
        act[i, j] = 0.0
    if not eco:
        return
    act[i, MEM] = s[i, M0]
    act[i, MEM + 1] = s[i, M1]
    act[i, ENERGY] = s[i, E] * 0.01
    act[i, DENSITY] = min(1.0, s[i, CROWD] * 0.12)
    if not signals:
        return
    x, y = s[i, X], s[i, Y]
    cx, cy = int(x / CELL), int(y / CELL)
    # Weighted hearing. Head list contains centers only, each source once.
    for yy in range(max(0, cy - 2), min(cols, cy + 3)):
        for xx in range(max(0, cx - 2), min(cols, cx + 3)):
            j = head[yy * cols + xx]
            while j >= 0:
                if j != i:
                    d = (x - s[j, X]) ** 2 + (y - s[j, Y]) ** 2
                    if d < 6400.0:
                        k = 0.4 * (1.0 - d / 6400.0)
                        for l in range(3):
                            act[i, SIG + l] += s[j, SA + l] * k
                j = nxt[j]
    for l in range(3):
        act[i, SIG + l] = math.tanh(act[i, SIG + l])


@njit(nogil=True, cache=True)
def inputs(n, s, act, eco, signals, side, head, nxt):
    cols = side // CELL
    for i in range(n):
        _inputs_one(i, s, act, eco, signals, side, head, nxt, cols)


@njit(nogil=True, parallel=True, cache=True)
def inputs_many(n, s, act, eco, signals, side, head, nxt):
    cols = side // CELL
    for i in prange(n):
        _inputs_one(i, s, act, eco, signals, side, head, nxt, cols)


@njit(cache=True, nogil=True)
def _perceive_one(i, s, g, act, eco, signals):
    mag, best = 0.0, 0
    for j in range(RAYS):
        if abs(act[i, j]) > mag:
            mag = abs(act[i, j])
            best = j
    s[i, NEAR] = mag
    s[i, LOOK] = (best - 11.5) * g[i, FOV] / (24 if g[i, FOV] > 6.28 else 23) if mag > 0 else 0.0
    if eco:
        s[i, M0] = 0.71 * s[i, M0] + 0.29 * act[i, TURN]
        s[i, M1] = 0.71 * s[i, M1] + 0.29 * act[i, THRUST]
        for l in range(3):
            s[i, SA + l] = act[i, CALL + l] if signals else 0.0


@njit(nogil=True, cache=True)
def perceive(n, s, g, act, eco, signals):
    for i in range(n):
        _perceive_one(i, s, g, act, eco, signals)


@njit(nogil=True, parallel=True, cache=True)
def perceive_many(n, s, g, act, eco, signals):
    for i in prange(n):
        _perceive_one(i, s, g, act, eco, signals)


@njit(cache=True, nogil=True)
def centers(n, s, side, head, nxt):
    head.fill(-1)
    cols = side // CELL
    for i in range(n):
        k = int(s[i, Y] / CELL) * cols + int(s[i, X] / CELL)
        nxt[i] = head[k]
        head[k] = i


@njit(cache=True, nogil=True)
def _move_one(i, s, b, g, act, side, eco, light, metabolism, fertility):
    pred = b[i, KIND] == 1
    s[i, AGE] += DT
    s[i, CD] = max(0.0, s[i, CD] - DT)
    s[i, FLASH] = max(0.0, s[i, FLASH] - DT * 3)
    s[i, HP] = min(1.0, s[i, HP] + DT * 0.045)
    turn = act[i, TURN]
    # A disconnected motor yields zero drive, including at genesis.
    drive = max(0.0, act[i, THRUST])
    if not pred:
        if s[i, E] <= 0.001:
            s[i, REST] = 1
        if s[i, E] >= 31.0:
            s[i, REST] = 0
        if s[i, REST]:
            drive = 0.0
            turn = 0.0
    angle = s[i, A] + turn * g[i, OMEGA] * DT
    vel = s[i, V] + (drive * g[i, VMAX] - s[i, V]) * 0.28
    x = s[i, X] + math.cos(angle) * vel * DT
    y = s[i, Y] + math.sin(angle) * vel * DT
    r = g[i, RAD]
    if x < r or x > side - r:
        angle = math.pi - angle
        x = min(side - r, max(r, x))
    if y < r or y > side - r:
        angle = -angle
        y = min(side - r, max(r, y))
    s[i, X], s[i, Y], s[i, V] = x, y, vel
    s[i, A] = (angle + math.pi) % math.tau - math.pi
    motion = (vel / 90.0) ** 2
    cost = 1.0
    if eco:
        cost = (
            0.36 * (r / 5.3) ** 2
            + 0.19 * g[i, RANGE] / 150.0
            + 0.15 * g[i, ARMOR]
            + 0.14 * g[i, POWER]
            + 0.16 * g[i, BURN]
            + 0.002 * g[i, NE]
            + 0.025 * g[i, NH]
        )
    if pred:
        s[i, E] -= DT * metabolism * cost * (2.15 + 4.0 * motion + 0.16 * abs(turn))
    else:
        crowd = 1.0 / (1.0 + 0.16 * s[i, CROWD]) if eco else 1.0
        if vel < 5.0:
            gain = 16.0 * light * crowd
        else:
            gain = -metabolism * cost * (2.0 + 13.0 * motion)
        s[i, E] = max(0.0, min(100.0, s[i, E] + DT * gain))
        s[i, PROG] += DT * fertility * crowd / g[i, NEED]
        if eco and s[i, E] <= 0.0:
            s[i, HP] -= DT * 0.18
            if s[i, HP] <= 0.0:
                s[i, E] = -1.0


@njit(nogil=True, cache=True)
def move(n, s, b, g, act, side, eco, light, metabolism, fertility):
    for i in range(n):
        _move_one(i, s, b, g, act, side, eco, light, metabolism, fertility)


@njit(nogil=True, parallel=True, cache=True)
def move_many(n, s, b, g, act, side, eco, light, metabolism, fertility, xy, offset, dead, killer):
    for i in prange(n):
        _move_one(i, s, b, g, act, side, eco, light, metabolism, fertility)
        xy[i, 0] = s[i, X]
        xy[i, 1] = s[i, Y]
        xy[i, 2] = g[i, RAD]
        offset[i, 0] = offset[i, 1] = 0.0
        killer[i] = -1
        dead[i] = s[i, E] < 0.0 or (b[i, KIND] == 1 and s[i, E] <= 0.0)


@njit(cache=True, nogil=True, inline="always")
def collide(i, j, s, b, g, act, offset, dead, killer, eco, digestion, fertility, dx, dy, d, dist):
    if b[i, KIND] != b[j, KIND]:
        hunter, victim = (i, j) if b[i, KIND] else (j, i)
        if not eco or (act[hunter, ATTACK] > -0.2 and s[hunter, CD] <= 0):
            if eco:
                s[victim, HP] -= (
                    (1.19 + 0.4 * act[hunter, ATTACK]) * g[hunter, POWER] / g[victim, ARMOR]
                )
                s[hunter, E] -= 0.8 * g[hunter, POWER]
                s[victim, FLASH] = 1.0
                if s[victim, HP] > 0.0:
                    s[hunter, CD] = 0.3
            if not eco or s[victim, HP] <= 0.0:
                dead[victim] = True
                killer[victim] = hunter
                b[hunter, EATEN] += 1
                s[hunter, FLASH] = 1.0
                if s[hunter, CD] <= 0.0:
                    b[hunter, FED] += 1
                    s[hunter, E] = min(
                        100.0, s[hunter, E] + (22.0 + s[victim, E] * 0.28 if eco else 47.0)
                    )
                    s[hunter, CD] = digestion
                    s[hunter, PROG] += fertility / g[hunter, NEED]
                return
    length = math.sqrt(d)
    if length < 1.0e-6:
        dx, dy, length = 1.0, 0.0, 1.0
    push = (dist - length) * 0.21 / length
    offset[i, 0] += dx * push
    offset[i, 1] += dy * push
    offset[j, 0] -= dx * push
    offset[j, 1] -= dy * push


@njit(cache=True, nogil=True)
def contacts(
    n,
    s,
    b,
    g,
    act,
    side,
    head,
    nxt,
    offset,
    dead,
    killer,
    eco,
    digestion,
    fertility,
    packed,
    xy,
    use_index,
):
    """One claim per victim. Cooldown kills do not transfer energy or progress."""
    cols = side // CELL
    if not use_index:
        for i in range(n):
            offset[i, 0] = offset[i, 1] = 0.0
            s[i, CROWD] = 0
            killer[i] = -1
            dead[i] = s[i, E] < 0.0 or (b[i, KIND] == 1 and s[i, E] <= 0.0)
    for i in range(n):
        if dead[i]:
            continue
        if use_index and packed[i, 0] == 0:
            continue
        if use_index and packed[i, 0] <= 8:
            for pair in range(1, packed[i, 0] + 1):
                j = packed[i, pair]
                if not dead[i] and not dead[j]:
                    dx, dy = xy[i, 0] - xy[j, 0], xy[i, 1] - xy[j, 1]
                    d = dx * dx + dy * dy
                    dist = xy[i, 2] + xy[j, 2]
                    collide(
                        i,
                        j,
                        s,
                        b,
                        g,
                        act,
                        offset,
                        dead,
                        killer,
                        eco,
                        digestion,
                        fertility,
                        dx,
                        dy,
                        d,
                        dist,
                    )
            continue
        x, y = s[i, X], s[i, Y]
        cx, cy = int(x / CELL), int(y / CELL)
        for yy in range(max(0, cy - 1), min(cols, cy + 2)):
            for xx in range(max(0, cx - 1), min(cols, cx + 2)):
                k = head[yy * cols + xx]
                while k > i:
                    j = k
                    k = nxt[j]
                    if dead[j] or dead[i]:
                        continue
                    dx, dy = x - s[j, X], y - s[j, Y]
                    d = dx * dx + dy * dy
                    if d > CELL * CELL:
                        continue
                    if not use_index:
                        s[i, CROWD] += 1.0
                        s[j, CROWD] += 1.0
                    dist = g[i, RAD] + g[j, RAD]
                    if d > dist * dist:
                        continue
                    collide(
                        i,
                        j,
                        s,
                        b,
                        g,
                        act,
                        offset,
                        dead,
                        killer,
                        eco,
                        digestion,
                        fertility,
                        dx,
                        dy,
                        d,
                        dist,
                    )
    if use_index:
        return
    for i in range(n):
        if offset[i, 0] == 0 and offset[i, 1] == 0:
            continue
        r = g[i, RAD]
        s[i, X] = min(side - r, max(r, s[i, X] + max(-r, min(r, offset[i, 0]))))
        s[i, Y] = min(side - r, max(r, s[i, Y] + max(-r, min(r, offset[i, 1]))))


@njit(cache=True, nogil=True, parallel=True)
def finish_many(n, s, xy, side, offset, counts):
    for i in prange(n):
        s[i, CROWD] = counts[i]
        if offset[i, 0] == 0 and offset[i, 1] == 0:
            continue
        r = xy[i, 2]
        s[i, X] = min(side - r, max(r, s[i, X] + max(-r, min(r, offset[i, 0]))))
        s[i, Y] = min(side - r, max(r, s[i, Y] + max(-r, min(r, offset[i, 1]))))


@njit(cache=True, nogil=True)
def candidates(n, s, b, act, dead, idx, eco):
    count = 0
    for i in range(n):
        if dead[i] or s[i, PROG] < 1.0:
            continue
        if eco and (s[i, E] < 65.0 or (act[i, DIVIDE] < -0.42 and s[i, PROG] < 1.75)):
            continue
        idx[count] = i
        count += 1
    return count


# Independent rows can use OpenMP in large populations. Keep small experiments
# serial to avoid team launch latency. Resolve contacts sequentially in ID-slot
# order after the parallel broad phase so no two hunters can claim one prey.


@njit(cache=True, nogil=True, parallel=True)
def broad(n, s, side, head, nxt, packed, counts):
    cols = side // CELL
    for i in prange(n):
        x, y = s[i, X], s[i, Y]
        cx, cy = int(x / CELL), int(y / CELL)
        close = 0
        crowd = 0
        for yy in range(max(0, cy - 1), min(cols, cy + 2)):
            for xx in range(max(0, cx - 1), min(cols, cx + 2)):
                j = head[yy * cols + xx]
                while j >= 0:
                    dx = x - s[j, X]
                    dy = y - s[j, Y]
                    d = dx * dx + dy * dy
                    if i != j and d <= CELL * CELL:
                        crowd += 1
                        if j > i:
                            r = s[i, 2] + s[j, 2]
                            if d <= r * r:
                                close += 1
                                if close <= 8:
                                    packed[i, close] = j
                    j = nxt[j]
        packed[i, 0] = close
        counts[i] = crowd
