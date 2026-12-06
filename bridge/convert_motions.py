"""Convert Kimodo BVH and Lida motion-library FBX files into unified Y-up studio motion JSONs (format v2).

Usage:
  1) BVH + FBX (Blender background; reads the FBX files and writes a raw cache next to the output):
     blender -b --factory-startup --python-exit-code 1 --python convert_motions.py -- --blender --lib "<motion library>" --out "<motion library>/studio_motions"
  2) Plain Python (needs numpy; BVH is read directly, FBX clips come from the raw cache written by 1):
     python convert_motions.py --lib "<motion library>" --out "<motion library>/studio_motions"
  Add --report <file.json> to write the before/after quality numbers.

What the converter does besides changing the format:
  - rotations are true deltas from the source rest pose (a T-pose with flat feet), so a target in its own
    T-pose keeps its own torso, shoulder and foot angles;
  - BVH joints with position channels use the channel as the joint position (not offset + channel);
  - the floor is put at y = 0, planted feet are pinned (no sliding, no sinking) and the legs are re-solved;
  - loopable clips (walk, idle, stance) are cut to whole cycles and closed, the others restart with a blend;
  - ankle targets, contact flags, the rest skeleton and a hand-pose hint are written for the viewer.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

FORMAT_VERSION = 2

HUMANOID_BONES = [
    "hips", "spine", "chest", "upperChest", "neck", "head",
    "leftShoulder", "leftUpperArm", "leftLowerArm", "leftHand",
    "rightShoulder", "rightUpperArm", "rightLowerArm", "rightHand",
    "leftUpperLeg", "leftLowerLeg", "leftFoot", "leftToes",
    "rightUpperLeg", "rightLowerLeg", "rightFoot", "rightToes",
]
BI = {b: i for i, b in enumerate(HUMANOID_BONES)}

HUMANOID_PARENT = {
    "hips": None,
    "spine": "hips",
    "chest": "spine",
    "upperChest": "chest",
    "neck": "upperChest",
    "head": "neck",
    "leftShoulder": "upperChest",
    "leftUpperArm": "leftShoulder",
    "leftLowerArm": "leftUpperArm",
    "leftHand": "leftLowerArm",
    "rightShoulder": "upperChest",
    "rightUpperArm": "rightShoulder",
    "rightLowerArm": "rightUpperArm",
    "rightHand": "rightLowerArm",
    "leftUpperLeg": "hips",
    "leftLowerLeg": "leftUpperLeg",
    "leftFoot": "leftLowerLeg",
    "leftToes": "leftFoot",
    "rightUpperLeg": "hips",
    "rightLowerLeg": "rightUpperLeg",
    "rightFoot": "rightLowerLeg",
    "rightToes": "rightFoot",
}
PI_ = [(-1 if HUMANOID_PARENT[b] is None else BI[HUMANOID_PARENT[b]]) for b in HUMANOID_BONES]

SOMA_TO_HUMANOID = {
    "Hips": "hips",
    "Spine1": "spine",
    "Spine2": "chest",
    "Chest": "upperChest",
    "Neck1": "neck",
    "Head": "head",
    "LeftShoulder": "leftShoulder",
    "LeftArm": "leftUpperArm",
    "LeftForeArm": "leftLowerArm",
    "LeftHand": "leftHand",
    "RightShoulder": "rightShoulder",
    "RightArm": "rightUpperArm",
    "RightForeArm": "rightLowerArm",
    "RightHand": "rightHand",
    "LeftLeg": "leftUpperLeg",
    "LeftShin": "leftLowerLeg",
    "LeftFoot": "leftFoot",
    "LeftToeBase": "leftToes",
    "RightLeg": "rightUpperLeg",
    "RightShin": "rightLowerLeg",
    "RightFoot": "rightFoot",
    "RightToeBase": "rightToes",
}

LIDA54_TO_HUMANOID = {
    "hips": "hips",
    "spine": "spine",
    "chest": "chest",
    "upper_chest": "upperChest",
    "neck": "neck",
    "head": "head",
    "shoulder.L": "leftShoulder",
    "upper_arm.L": "leftUpperArm",
    "lower_arm.L": "leftLowerArm",
    "hand.L": "leftHand",
    "shoulder.R": "rightShoulder",
    "upper_arm.R": "rightUpperArm",
    "lower_arm.R": "rightLowerArm",
    "hand.R": "rightHand",
    "upper_leg.L": "leftUpperLeg",
    "lower_leg.L": "leftLowerLeg",
    "foot.L": "leftFoot",
    "toes.L": "leftToes",
    "upper_leg.R": "rightUpperLeg",
    "lower_leg.R": "rightLowerLeg",
    "foot.R": "rightFoot",
    "toes.R": "rightToes",
}

# id, label, category, file, options
#   loop: "cycle" = cut to whole cycles and close the loop, "restart" = play once, then blend back to the start
#   hands: hand pose the viewer uses while the clip plays (the clips carry no finger motion)
KIMODO_SPECS = [
    ("K001", "回し蹴り", "08_格闘・アクション", "roundhouse_kick.bvh", {"hands": ["fist", "fist"]}),
    ("K002", "パンチ連撃", "08_格闘・アクション", "punch_combo.bvh", {"hands": ["fist", "fist"]}),
    ("K003", "前蹴り（ハイキック）", "08_格闘・アクション", "front_high_kick.bvh", {"hands": ["fist", "fist"]}),
    ("K004", "格闘構え", "08_格闘・アクション", "fighting_stance.bvh", {"hands": ["fist", "fist"], "loop": "cycle", "min_cycle_sec": 2.0}),
]

# Clips whose standing knee points outward by more than about 15 degrees in the library list are left out
# (M006, M027, M053 were in the first selection).
CURATED_FBX_SPECS = [
    ("M002", "ふつうに歩く", {"loop": "cycle"}),
    ("M008", "急ぎ足で歩く", {"loop": "cycle"}),
    ("M021", "立って遠くを見る", {"loop": "cycle", "min_cycle_sec": 2.5}),
    ("M030", "頭を右へ回して見送る", {}),
    ("M034", "右の手のひらを上げて受ける", {}),
    ("M041", "一歩前へ出て両腕を開く", {}),
    ("M060", "1回転して片手を差し出す", {}),
    ("M074", "両腕を広げて回り片手を掲げる", {}),
    ("M085", "両腕を天へ掲げて止まる", {}),
    ("M073", "膝を抱える跳躍", {}),
    ("M078", "跳んで片膝をつく", {}),
    ("M086", "振りかぶって斬り下ろし", {"hands": ["fist", "fist"]}),
    ("M090", "斬り上げ三連から突き", {"hands": ["relax", "fist"]}),
    ("M100", "下段の回転斬り", {"hands": ["relax", "fist"]}),
]

SOMA_TOE_HEIGHT = 0.02  # height of the toe-base joint above the floor when the foot is flat (m)


# --------------------------------------------------------------------------------------------------
# small math helpers
# --------------------------------------------------------------------------------------------------
def _rot_x(rad):
    c, s = math.cos(rad), math.sin(rad)
    return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]])


def _rot_y(rad):
    c, s = math.cos(rad), math.sin(rad)
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]])


def _rot_z(rad):
    c, s = math.cos(rad), math.sin(rad)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def _unit(v):
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-12 else v * 0.0


def _arc(a, b):
    """Shortest-arc rotation matrix taking unit vector a onto unit vector b."""
    a = _unit(np.asarray(a, dtype=float))
    b = _unit(np.asarray(b, dtype=float))
    v = np.cross(a, b)
    c = float(np.clip(np.dot(a, b), -1.0, 1.0))
    if c > 1.0 - 1e-10:
        return np.eye(3)
    if c < -1.0 + 1e-10:
        ref = np.array([1.0, 0.0, 0.0]) if abs(a[0]) < 0.8 else np.array([0.0, 1.0, 0.0])
        ax = _unit(np.cross(a, ref))
        return 2.0 * np.outer(ax, ax) - np.eye(3)
    k = np.array([[0.0, -v[2], v[1]], [v[2], 0.0, -v[0]], [-v[1], v[0], 0.0]])
    return np.eye(3) + k + k @ k * (1.0 / (1.0 + c))


def _m2q(m):
    """3x3 rotation -> quaternion xyzw."""
    t = m[0][0] + m[1][1] + m[2][2]
    if t > 0.0:
        s = math.sqrt(t + 1.0) * 2.0
        w = 0.25 * s
        x = (m[2][1] - m[1][2]) / s
        y = (m[0][2] - m[2][0]) / s
        z = (m[1][0] - m[0][1]) / s
    elif m[0][0] > m[1][1] and m[0][0] > m[2][2]:
        s = math.sqrt(1.0 + m[0][0] - m[1][1] - m[2][2]) * 2.0
        w = (m[2][1] - m[1][2]) / s
        x = 0.25 * s
        y = (m[0][1] + m[1][0]) / s
        z = (m[0][2] + m[2][0]) / s
    elif m[1][1] > m[2][2]:
        s = math.sqrt(1.0 + m[1][1] - m[0][0] - m[2][2]) * 2.0
        w = (m[0][2] - m[2][0]) / s
        x = (m[0][1] + m[1][0]) / s
        y = 0.25 * s
        z = (m[1][2] + m[2][1]) / s
    else:
        s = math.sqrt(1.0 + m[2][2] - m[0][0] - m[1][1]) * 2.0
        w = (m[1][0] - m[0][1]) / s
        x = (m[0][2] + m[2][0]) / s
        y = (m[1][2] + m[2][1]) / s
        z = 0.25 * s
    q = np.array([x, y, z, w], dtype=float)
    return q / (np.linalg.norm(q) or 1.0)


def _q2m(q):
    x, y, z, w = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


def _qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return np.array([
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    ])


def _qconj(q):
    return np.array([-q[0], -q[1], -q[2], q[3]])


def _qslerp(a, b, t):
    d = float(np.dot(a, b))
    if d < 0.0:
        b = -b
        d = -d
    if d > 0.9995:
        r = a + (b - a) * t
        return r / (np.linalg.norm(r) or 1.0)
    th0 = math.acos(min(1.0, d))
    th = th0 * t
    s0 = math.cos(th) - d * math.sin(th) / math.sin(th0)
    s1 = math.sin(th) / math.sin(th0)
    return a * s0 + b * s1


def _smoothstep(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3.0 - 2.0 * x)


def _heading(d_hips):
    """Yaw (about +Y) of the hips; 0 = facing +Z."""
    f = d_hips @ np.array([0.0, 0.0, 1.0])
    if f[0] * f[0] + f[2] * f[2] < 0.04:  # lying flat: use the side axis
        r = d_hips @ np.array([1.0, 0.0, 0.0])
        return math.atan2(-r[2], r[0])
    return math.atan2(f[0], f[2])


# --------------------------------------------------------------------------------------------------
# pose representation: D (F, B, 3, 3) world delta rotations from the rest pose, H (F, 3) hips position
# --------------------------------------------------------------------------------------------------
def fk(D, H, rest):
    """Joint positions (F, B, 3) for world deltas D, hips positions H and rest joint positions."""
    F = D.shape[0]
    P = np.zeros((F, len(HUMANOID_BONES), 3))
    for b, p in enumerate(PI_):
        if p < 0:
            P[:, b] = H
        else:
            P[:, b] = P[:, p] + np.einsum("fij,j->fi", D[:, p], rest[b] - rest[p])
    return P


def to_rel(D):
    """World deltas -> parent-relative quaternions (F, B, 4), sign-continuous over time."""
    F, B = D.shape[:2]
    Q = np.zeros((F, B, 4))
    for f in range(F):
        for b, p in enumerate(PI_):
            m = D[f, b] if p < 0 else D[f, p].T @ D[f, b]
            q = _m2q(m)
            if f > 0 and np.dot(q, Q[f - 1, b]) < 0.0:
                q = -q
            Q[f, b] = q
    return Q


def from_rel(Q):
    F, B = Q.shape[:2]
    D = np.zeros((F, B, 3, 3))
    for f in range(F):
        for b, p in enumerate(PI_):
            m = _q2m(Q[f, b] / (np.linalg.norm(Q[f, b]) or 1.0))
            D[f, b] = m if p < 0 else D[f, p] @ m
    return D


def smooth_rel(Q, sigma):
    """Gaussian smoothing of sign-continuous quaternion tracks (sigma in frames)."""
    if sigma <= 0.0:
        return Q
    r = max(1, int(math.ceil(sigma * 3)))
    w = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    w /= w.sum()
    F = Q.shape[0]
    idx = np.clip(np.arange(F)[:, None] + np.arange(-r, r + 1)[None, :], 0, F - 1)
    out = np.einsum("fkbc,k->fbc", Q[idx], w)
    out /= np.linalg.norm(out, axis=2, keepdims=True)
    return out


def apply_root(D, H, extra, yaw, dx, dz):
    """Apply a ground-plane rigid transform (rotate about the origin by yaw, then translate)."""
    R = _rot_y(yaw)
    D2 = D.copy()
    D2[:] = np.einsum("ij,fbjk->fbik", R, D)
    H2 = H @ R.T + np.array([dx, 0.0, dz])
    extra2 = [None if e is None else (e @ R.T + np.array([dx, 0.0, dz])) for e in extra]
    return D2, H2, extra2


def root_of(D, H, f):
    return float(H[f, 0]), float(H[f, 2]), _heading(D[f, 0])


def root_delta(a, b):
    """Transform G (yaw, dx, dz) with G * a = b for roots a, b = (x, z, yaw)."""
    yaw = b[2] - a[2]
    yaw = (yaw + math.pi) % (2.0 * math.pi) - math.pi
    R = _rot_y(yaw)
    pa = R @ np.array([a[0], 0.0, a[1]])
    return yaw, b[0] - pa[0], b[1] - pa[2]


# --------------------------------------------------------------------------------------------------
# legs: two-bone IK in world space (the same solve is done again in the viewer for the target body)
# --------------------------------------------------------------------------------------------------
LEGS = {
    "left": ("leftUpperLeg", "leftLowerLeg", "leftFoot", "leftToes"),
    "right": ("rightUpperLeg", "rightLowerLeg", "rightFoot", "rightToes"),
}


def solve_leg(d_hips, d_up, d_lo, hip_pos, rest_up, rest_knee, rest_ankle, goal):
    """Return new world deltas (d_up, d_lo) so that the ankle reaches goal. The knee keeps its bend plane."""
    a_vec = rest_knee - rest_up
    b_vec = rest_ankle - rest_knee
    la = float(np.linalg.norm(a_vec))
    lb = float(np.linalg.norm(b_vec))
    knee = hip_pos + d_up @ a_vec
    ankle = knee + d_lo @ b_vec
    t = goal - hip_pos
    d = float(np.linalg.norm(t))
    if d < 1e-6:
        return d_up, d_lo, False
    reach = (la + lb) * 0.9995
    clamped = d > reach
    d = min(max(d, abs(la - lb) + 1e-4), reach)
    tdir = t / np.linalg.norm(t)
    # bend-plane normal: from the current pose, or the knee hinge axis when the leg is straight
    n = np.cross(knee - hip_pos, ankle - hip_pos)
    if np.linalg.norm(n) < 1e-5 * la * lb or np.linalg.norm(n) < 0.02 * la * lb:
        n = d_lo @ np.array([1.0, 0.0, 0.0])
        if np.dot(n, np.cross(d_up @ np.array([0.0, -1.0, 0.0]), d_up @ np.array([0.0, 0.0, 1.0]))) < 0:
            n = -n
        n = np.cross(tdir, np.cross(n, tdir))  # keep it perpendicular to the target line
        n = _unit(n)
        u = _unit(np.cross(n, tdir))
        fwd = d_up @ np.array([0.0, 0.0, 1.0])
        if np.dot(u, fwd) < 0:
            u = -u
    else:
        n = _unit(n)
        u = _unit(np.cross(n, tdir))
        if np.dot(u, knee - hip_pos) < 0:
            u = -u
    cos_a = (la * la + d * d - lb * lb) / (2.0 * la * d)
    cos_a = min(1.0, max(-1.0, cos_a))
    sin_a = math.sqrt(max(0.0, 1.0 - cos_a * cos_a))
    knee_new = hip_pos + tdir * (la * cos_a) + u * (la * sin_a)
    ankle_new = hip_pos + tdir * d
    r1 = _arc(knee - hip_pos, knee_new - hip_pos)
    d_up_new = r1 @ d_up
    lo_dir = r1 @ (ankle - knee)
    r2 = _arc(lo_dir, ankle_new - knee_new)
    d_lo_new = r2 @ r1 @ d_lo
    return d_up_new, d_lo_new, clamped


# --------------------------------------------------------------------------------------------------
# cleaning
# --------------------------------------------------------------------------------------------------
def _runs(mask):
    out = []
    s = None
    for i, v in enumerate(mask):
        if v and s is None:
            s = i
        if (not v) and s is not None:
            out.append((s, i - 1))
            s = None
    if s is not None:
        out.append((s, len(mask) - 1))
    return out


def detect_contacts(toe, toe_h, fps):
    """Planted-foot flags from the toe-base joint: low and slow."""
    F = toe.shape[0]
    v = np.zeros(F)
    if F > 2:
        dv = np.linalg.norm((toe[2:, [0, 2]] - toe[:-2, [0, 2]]), axis=1) * fps * 0.5
        v[1:-1] = dv
        v[0] = v[1]
        v[-1] = v[-2]
    k = np.ones(3) / 3.0
    v = np.convolve(np.pad(v, 1, mode="edge"), k, mode="valid")
    low = (toe[:, 1] - toe_h) < 0.035
    mask = low & (v < 0.25)
    # fill short gaps, drop short runs
    runs = _runs(mask)
    for (s0, e0), (s1, e1) in zip(runs, runs[1:]):
        if s1 - e0 - 1 <= 2:
            mask[e0:s1 + 1] = True
    for s, e in _runs(mask):
        if e - s + 1 < 4:
            mask[s:e + 1] = False
    return mask


def pin_feet(D, H, rest, ankle_h, toe_h, fps, ramp=6):
    """Pin planted feet and re-solve the legs. Returns D, ankle targets, contact flags and numbers."""
    F = D.shape[0]
    P = fk(D, H, rest)
    D = D.copy()
    targets = {}
    contacts = {}
    info = {"clamped": 0, "max_corr_cm": 0.0}
    for side, (up, lo, ft, to) in LEGS.items():
        iu, il, ifo, ito = BI[up], BI[lo], BI[ft], BI[to]
        ankle = P[:, ifo].copy()
        toe = P[:, ito].copy()
        mask = detect_contacts(toe, toe_h, fps)
        num = np.zeros((F, 3))
        den = np.zeros(F)
        for s, e in _runs(mask):
            anchor = toe[s:e + 1].mean(axis=0)
            anchor[1] = toe_h
            c = anchor[None, :] - toe[s:e + 1]
            num[s:e + 1] += c
            den[s:e + 1] += 1.0
            for k in range(1, ramp + 1):
                w = _smoothstep(1.0 - k / (ramp + 1.0))
                if s - k >= 0 and not mask[s - k]:
                    num[s - k] += w * c[0]
                    den[s - k] += w
                if e + k < F and not mask[e + k]:
                    num[e + k] += w * c[-1]
                    den[e + k] += w
        corr = num / np.maximum(den, 1.0)[:, None]
        # never below the floor (heel or toe)
        lift = np.maximum(0.0, np.maximum(toe_h - (toe[:, 1] + corr[:, 1]), (ankle_h - 0.004) - (ankle[:, 1] + corr[:, 1])))
        corr[:, 1] += lift
        goal = ankle + corr
        info["max_corr_cm"] = max(info["max_corr_cm"], float(np.abs(corr).max()) * 100.0)
        targets[side] = goal
        contacts[side] = mask

    # a pinned foot can end up farther away than the leg is long: move the hips just enough, smoothly
    shift = np.zeros((F, 3))
    for _ in range(4):
        step = np.zeros((F, 3))
        for side, (up, lo, ft, to) in LEGS.items():
            iu, il, ifo = BI[up], BI[lo], BI[ft]
            reach = (np.linalg.norm(rest[il] - rest[iu]) + np.linalg.norm(rest[ifo] - rest[il])) * 0.997
            t = targets[side] - (P[:, iu] + shift)
            d = np.linalg.norm(t, axis=1)
            over = np.maximum(0.0, d - reach)
            step += t / np.maximum(d, 1e-9)[:, None] * over[:, None]
        if float(np.abs(step).max()) < 1e-5:
            break
        shift += step
        k = np.exp(-0.5 * (np.arange(-6, 7) / 2.0) ** 2)
        k /= k.sum()
        pad = np.pad(shift, ((6, 6), (0, 0)), mode="edge")
        sm = np.stack([np.convolve(pad[:, a], k, mode="valid") for a in range(3)], axis=1)
        # keep at least the needed amount at the frames that need it
        shift = np.where(np.abs(sm) > np.abs(shift), sm, shift)
    info["max_hips_shift_cm"] = round(float(np.abs(shift).max()) * 100.0, 2)
    H2 = H + shift
    P = fk(D, H2, rest)
    for side, (up, lo, ft, to) in LEGS.items():
        iu, il, ifo = BI[up], BI[lo], BI[ft]
        for f in range(F):
            d_up, d_lo, clamped = solve_leg(D[f, 0], D[f, iu], D[f, il], P[f, iu], rest[iu], rest[il], rest[ifo], targets[side][f])
            D[f, iu] = d_up
            D[f, il] = d_lo
            if clamped:
                info["clamped"] += 1
    return D, H2, targets, contacts, info


def foot_numbers(D, H, rest, contacts, ankle_h, toe_h, fps):
    """Sliding and floor numbers for a pose sequence, using the given contact flags."""
    P = fk(D, H, rest)
    out = {}
    slide_max = 0.0
    slide_sum = 0.0
    n = 0
    lo_toe = 9.0
    lo_ank = 9.0
    for side, (up, lo, ft, to) in LEGS.items():
        toe = P[:, BI[to]]
        ank = P[:, BI[ft]]
        lo_toe = min(lo_toe, float((toe[:, 1] - toe_h).min()))
        lo_ank = min(lo_ank, float((ank[:, 1] - ankle_h).min()))
        m = contacts[side]
        for s, e in _runs(m):
            if e > s:
                d = np.linalg.norm(np.diff(toe[s:e + 1][:, [0, 2]], axis=0), axis=1) * fps
                slide_max = max(slide_max, float(d.max()))
                slide_sum += float(d.sum())
                n += len(d)
    out["slide_avg_cm_s"] = round(slide_sum / n * 100.0, 2) if n else 0.0
    out["slide_max_cm_s"] = round(slide_max * 100.0, 2)
    out["toe_lowest_cm"] = round(lo_toe * 100.0, 2)
    out["heel_lowest_cm"] = round(lo_ank * 100.0, 2)
    return out


def jitter_number(D, H, rest, fps):
    """Frame-to-frame shake of hands and head in mm: what a 5-frame smoothing would remove."""
    P = fk(D, H, rest)[:, [BI["leftHand"], BI["rightHand"], BI["head"]]]
    if P.shape[0] < 7:
        return 0.0
    k = np.array([1.0, 4.0, 6.0, 4.0, 1.0]) / 16.0
    sm = sum(k[i] * P[i:P.shape[0] - 4 + i] for i in range(5))
    r = P[2:-2] - sm
    return round(float(np.sqrt((r ** 2).sum(axis=2).mean())) * 1000.0, 2)


def _pose_feature(D, H, rest):
    """Root-aligned joint positions (F, B*3) for comparing poses."""
    F = D.shape[0]
    P = fk(D, H, rest)
    out = np.zeros((F, P.shape[1], 3))
    for f in range(F):
        R = _rot_y(-_heading(D[f, 0]))
        q = P[f] - np.array([H[f, 0], 0.0, H[f, 2]])
        out[f] = q @ R.T
    return out.reshape(F, -1)


def find_cycle(D, H, rest, fps, min_sec=0.9):
    """Pick frames (i, j) so that pose and velocity at j match i best; prefers longer spans."""
    F = D.shape[0]
    X = _pose_feature(D, H, rest)
    V = np.zeros_like(X)
    V[1:-1] = (X[2:] - X[:-2]) * 0.5 * fps
    V[0] = V[1]
    V[-1] = V[-2]
    min_len = max(8, int(round(min_sec * fps)))
    best = None
    for i in range(1, max(2, F // 3)):
        for j in range(i + min_len, F - 1):
            c = float(((X[i] - X[j]) ** 2).mean()) + 0.02 * float(((V[i] - V[j]) ** 2).mean())
            c = c / (1.0 + 0.6 * (j - i) / F)  # a longer loop is worth a slightly worse match
            if best is None or c < best[0]:
                best = (c, i, j)
    if best is None:
        return 0, F - 1, 0.0
    return best[1], best[2], best[0]


def close_loop(D, H, i, j, fps):
    """Cut to frames i..j-1 and bend the tail so that frame j would equal frame i (root motion aside)."""
    L = j - i
    Dc = D[i:j + 1].copy()
    Hc = H[i:j + 1].copy()
    # work in the heading frame of each frame for the hips; other bones are parent-relative already
    yaws = np.array([_heading(Dc[f, 0]) for f in range(L + 1)])
    Q = to_rel(Dc)
    for f in range(L + 1):
        Q[f, 0] = _m2q(_rot_y(-yaws[f]) @ Dc[f, 0])
        if f > 0 and np.dot(Q[f, 0], Q[f - 1, 0]) < 0:
            Q[f, 0] = -Q[f, 0]
    K = max(4, min(L // 2, int(round(0.6 * fps))))
    y_gap = Hc[0, 1] - Hc[L, 1]
    for b in range(Q.shape[1]):
        dq = _qmul(_qconj(Q[L, b]), Q[0, b])
        if dq[3] < 0:
            dq = -dq
        ident = np.array([0.0, 0.0, 0.0, 1.0])
        for f in range(L - K, L + 1):
            w = _smoothstep((f - (L - K)) / K)
            Q[f, b] = _qmul(Q[f, b], _qslerp(ident, dq, w))
    for f in range(L - K, L + 1):
        w = _smoothstep((f - (L - K)) / K)
        Hc[f, 1] += y_gap * w
    Q2 = Q.copy()
    for f in range(L + 1):
        Q2[f, 0] = _m2q(_rot_y(yaws[f]) @ _q2m(Q[f, 0] / np.linalg.norm(Q[f, 0])))
    Dn = from_rel(Q2)
    return Dn, Hc  # L + 1 frames; the last one is the start of the next cycle


def _axis_rot(axis, rad):
    a = _unit(np.asarray(axis, dtype=float))
    k = np.array([[0.0, -a[2], a[1]], [a[2], 0.0, -a[0]], [-a[1], a[0], 0.0]])
    return np.eye(3) + math.sin(rad) * k + (1.0 - math.cos(rad)) * (k @ k)


def relax_hanging_arms(D, target_deg):
    """Bring arms that simply hang closer to the body.

    The library clips were made for a character with a wide skirt, so a hanging arm is held 20-27 degrees
    away from the body. While an arm points down, the part of that angle above target_deg is taken out
    (arms that are raised or reaching are left alone).
    """
    D = D.copy()
    target = math.radians(target_deg)
    biggest = 0.0
    for side, sign in (("left", 1.0), ("right", -1.0)):
        iu, il, ih = BI[side + "UpperArm"], BI[side + "LowerArm"], BI[side + "Hand"]
        rest_dir = np.array([sign, 0.0, 0.0])
        for f in range(D.shape[0]):
            chest = D[f, BI["upperChest"]]
            v = chest.T @ (D[f, iu] @ rest_dir)  # upper-arm direction in the chest frame
            down = -v[1]
            hang = _smoothstep((down - 0.70) / 0.22)
            if hang <= 0.0:
                continue
            abd = math.atan2(v[0] * sign, down)  # sideways angle away from the body
            cut = max(0.0, abd - target) * hang
            if cut <= 1e-4:
                continue
            biggest = max(biggest, cut)
            r = _axis_rot(chest @ np.array([0.0, 0.0, 1.0]), -cut * sign)
            for b in (iu, il, ih):
                D[f, b] = r @ D[f, b]
    return D, round(math.degrees(biggest), 1)


def _frame(primary, secondary):
    """Orthonormal frame (columns) whose first axis is primary and whose second leans toward secondary."""
    x = _unit(np.asarray(primary, dtype=float))
    s = np.asarray(secondary, dtype=float)
    y = s - np.dot(s, x) * x
    if np.linalg.norm(y) < 1e-6:
        ref = np.array([0.0, 0.0, 1.0]) if abs(x[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
        y = ref - np.dot(ref, x) * x
    y = _unit(y)
    return np.stack([x, y, np.cross(x, y)], axis=1)


def fix_leg_twist(D, H, rest):
    """Rebuild the twist of thighs and shins so that the knee faces where the leg bends (or where the foot points).

    Captured clips often leave a straight leg twisted by tens of degrees because the twist of a straight
    leg cannot be seen in joint positions. On a skinned character that shows as a sideways kneecap.
    The joint positions do not change. Returns the largest twist that was removed (degrees).
    """
    D = D.copy()
    P = fk(D, H, rest)
    zref = np.array([0.0, 0.0, 1.0])
    worst = 0.0
    hyper = 0.0
    for side, (up, lo, ft, to) in LEGS.items():
        iu, il, ifo = BI[up], BI[lo], BI[ft]
        rest_a = _frame(rest[il] - rest[iu], zref)
        rest_b = _frame(rest[ifo] - rest[il], zref)
        for f in range(D.shape[0]):
            h, k, a = P[f, iu], P[f, il], P[f, ifo]
            fwd_foot = D[f, ifo] @ zref
            # a knee that bends backward (capture error on a nearly straight leg) is moved to just in
            # front of the hip-ankle line; on another body the leg solver would otherwise fold it backward
            line = _unit(a - h)
            fp = fwd_foot - np.dot(fwd_foot, line) * line
            if np.linalg.norm(fp) > 0.2:
                fp = _unit(fp)
                e = float(np.dot(k - (h + line * np.dot(k - h, line)), fp))
                if e < 0.004:
                    k = k + fp * (0.004 - e)
                    hyper = max(hyper, 0.004 - e)
            a_dir = _unit(k - h)
            b_dir = _unit(a - k)
            s = float(np.linalg.norm(np.cross(a_dir, b_dir)))
            fwd_bent = _unit(k - (h + a) * 0.5)
            w = _smoothstep((s - 0.08) / 0.25)
            if np.dot(fwd_bent, fwd_foot) < -0.2:
                w = 0.0  # knee behind the hip-ankle line: trust the foot
            fwd = _unit(w * fwd_bent + (1.0 - w) * _unit(fwd_foot))
            new_up = _frame(a_dir, fwd) @ rest_a.T
            new_lo = _frame(b_dir, fwd) @ rest_b.T
            for old, new in ((D[f, iu], new_up), (D[f, il], new_lo)):
                c = (np.trace(old.T @ new) - 1.0) * 0.5
                worst = max(worst, math.degrees(math.acos(min(1.0, max(-1.0, c)))))
            D[f, iu] = new_up
            D[f, il] = new_lo
    return D, round(worst, 1)


def soften_shoulders(D, keep):
    """Scale the collarbone rotation (relative to the chest) by keep; arm orientations stay as they are."""
    D = D.copy()
    ident = np.array([0.0, 0.0, 0.0, 1.0])
    for name in ("leftShoulder", "rightShoulder"):
        i = BI[name]
        c = BI["upperChest"]
        for f in range(D.shape[0]):
            q = _m2q(D[f, c].T @ D[f, i])
            if q[3] < 0:
                q = -q
            D[f, i] = D[f, c] @ _q2m(_qslerp(ident, q, keep))
    return D


def clean_clip(raw, opts):
    """raw: dict(D, H, rest, fps, ankle_h, toe_h). Returns the cleaned clip and before/after numbers."""
    D = raw["D"].astype(float)
    H = raw["H"].astype(float)
    rest = raw["rest"].astype(float)
    fps = int(raw["fps"])
    ankle_h = float(raw["ankle_h"])
    toe_h = float(raw["toe_h"])
    loop_mode = opts.get("loop", "restart")
    report = {}

    # start above the origin
    H = H - np.array([H[0, 0], 0.0, H[0, 2]])

    if float(opts.get("arm_relax", 0.0)) > 0.0:
        D, report["arm_relax_max_deg"] = relax_hanging_arms(D, float(opts["arm_relax"]))
    if float(opts.get("shoulder_keep", 1.0)) < 1.0:
        D = soften_shoulders(D, float(opts["shoulder_keep"]))
    if opts.get("leg_twist", True):
        D, report["leg_twist_removed_deg"] = fix_leg_twist(D, H, rest)

    # floor: the lowest the toes and heels usually get becomes the floor
    P = fk(D, H, rest)
    clear = np.minimum(
        np.minimum(P[:, BI["leftToes"], 1] - toe_h, P[:, BI["rightToes"], 1] - toe_h),
        np.minimum(P[:, BI["leftFoot"], 1] - ankle_h, P[:, BI["rightFoot"], 1] - ankle_h),
    )
    floor = float(np.percentile(clear, 5))
    report["floor_shift_cm"] = round(-floor * 100.0, 2)
    H[:, 1] -= floor

    # kneeling: captured clips leave the knees hovering. While a knee is low, the body comes down until
    # the knee, the ankle or the toe base rests on the floor (whichever touches first).
    P = fk(D, H, rest)
    drop = np.zeros(D.shape[0])
    for f in range(D.shape[0]):
        best = 0.0
        for side, (up, lo, ft, to) in LEGS.items():
            ky = float(P[f, BI[lo], 1])
            w = _smoothstep((0.30 - ky) / 0.10)
            if w <= 0.0:
                continue
            room = min(ky - 0.06, float(P[f, BI[ft], 1]) - 0.05, float(P[f, BI[to], 1]) - 0.025)
            other = [s2 for s2 in LEGS if s2 != side][0]
            ft2, to2 = LEGS[other][2], LEGS[other][3]
            room = min(room, float(P[f, BI[ft2], 1]) - 0.05, float(P[f, BI[to2], 1]) - 0.025)
            best = max(best, w * max(0.0, room))
        drop[f] = best
    if drop.max() > 0.01:
        k = np.exp(-0.5 * (np.arange(-9, 10) / 3.0) ** 2)
        drop = np.convolve(np.pad(drop, 9, mode="edge"), k / k.sum(), mode="valid")
        H[:, 1] -= drop
        report["kneel_drop_cm"] = round(float(drop.max()) * 100.0, 1)

    raw_contacts = {}
    P = fk(D, H, rest)
    for side, (up, lo, ft, to) in LEGS.items():
        raw_contacts[side] = detect_contacts(P[:, BI[to]], toe_h, fps)
    report["before"] = foot_numbers(D, H, rest, raw_contacts, ankle_h, toe_h, fps)
    report["before"]["jitter"] = jitter_number(D, H, rest, fps)
    report["frames_in"] = int(D.shape[0])

    sigma = float(opts.get("smooth", 0.0))
    if sigma > 0.0:
        D = from_rel(smooth_rel(to_rel(D), sigma))

    cut = None
    if loop_mode in ("cycle", "closed"):
        if loop_mode == "closed":  # authored clip that already ends where it starts
            i, j, cost = 0, D.shape[0], 0.0
            Dn, Hn = np.concatenate([D, D[:1]]), np.concatenate([H, H[:1]])
        else:
            i, j, cost = find_cycle(D, H, rest, fps, float(opts.get("min_cycle_sec", 0.9)))
            Dn, Hn = close_loop(D, H, i, j, fps)
        Hn = Hn - np.array([Hn[0, 0], 0.0, Hn[0, 2]])
        L = j - i
        delta = root_delta(root_of(Dn, Hn, 0), root_of(Dn, Hn, L))
        # three copies in a row so that contacts which cross the loop point are pinned consistently
        Ds, Hs = [Dn[:L]], [Hn[:L]]
        g = (0.0, 0.0, 0.0)
        for _ in range(2):
            yaw = g[0] + delta[0]
            R = _rot_y(g[0])
            t = R @ np.array([delta[1], 0.0, delta[2]]) + np.array([g[1], 0.0, g[2]])
            g = (yaw, float(t[0]), float(t[2]))
            D2, H2, _ = apply_root(Dn[:L], Hn[:L], [], g[0], g[1], g[2])
            Ds.append(D2)
            Hs.append(H2)
        Dt = np.concatenate(Ds)
        Ht = np.concatenate(Hs)
        Dt, Ht, tg, ct, info = pin_feet(Dt, Ht, rest, ankle_h, toe_h, fps)
        # take the middle copy and bring it back to the origin
        yaw_i = -delta[0]
        Ri = _rot_y(yaw_i)
        ti = -(Ri @ np.array([delta[1], 0.0, delta[2]]))
        sl = slice(L, 2 * L)
        D, H, ex = apply_root(Dt[sl], Ht[sl], [tg["left"][sl], tg["right"][sl]], yaw_i, float(ti[0]), float(ti[2]))
        targets = {"left": ex[0], "right": ex[1]}
        contacts = {"left": ct["left"][sl], "right": ct["right"][sl]}
        loop = {"type": "cycle", "delta": [round(delta[1], 4), round(delta[2], 4), round(delta[0], 5)], "blend": 0}
        cut = [int(i), int(j)] if loop_mode == "cycle" else None
        report["cycle_cost"] = round(float(cost), 6)
    else:
        D, H, targets, contacts, info = pin_feet(D, H, rest, ankle_h, toe_h, fps)
        F = D.shape[0]
        delta = root_delta(root_of(D, H, 0), root_of(D, H, F - 1))
        loop = {
            "type": "restart",
            "delta": [round(delta[1], 4), round(delta[2], 4), round(delta[0], 5)],
            "blend": int(round(0.4 * fps)),
            "hold": int(round(0.35 * fps)),
        }

    report["after"] = foot_numbers(D, H, rest, contacts, ankle_h, toe_h, fps)
    report["after"]["jitter"] = jitter_number(D, H, rest, fps)
    report["ik_clamped_frames"] = info["clamped"]
    report["max_foot_correction_cm"] = round(info["max_corr_cm"], 2)
    report["frames_out"] = int(D.shape[0])
    if cut:
        report["cycle_frames"] = cut
    return {
        "D": D, "H": H, "rest": rest, "fps": fps, "ankle_h": ankle_h, "toe_h": toe_h,
        "targets": targets, "contacts": contacts, "loop": loop,
    }, report


def build_json(clip, motion_id, name, category, source, opts):
    D, H, rest = clip["D"], clip["H"], clip["rest"]
    F = D.shape[0]
    Q = to_rel(D)
    hips_h = float(rest[0, 1])
    hands = opts.get("hands", ["relax", "relax"])
    # toe-base targets: the ankle target plus the posed foot; the viewer pins the toes of bodies with other foot lengths
    toe = {}
    for side, (up, lo, ft, to) in LEGS.items():
        toe[side] = clip["targets"][side] + np.einsum("fij,j->fi", D[:, BI[ft]], rest[BI[to]] - rest[BI[ft]])
    data = {
        "version": FORMAT_VERSION,
        "id": motion_id,
        "name": name,
        "category": category,
        "source": source,
        "fps": int(clip["fps"]),
        "frames": int(F),
        "hips_height": round(hips_h, 4),
        "ankle_height": round(float(clip["ankle_h"]), 4),
        "toe_height": round(float(clip["toe_h"]), 4),
        "loop": clip["loop"],
        "hands": dict({"left": hands[0], "right": hands[1]}, **({"weight": opts["hand_weight"]} if opts.get("hand_weight") else {})),
        "bones": list(HUMANOID_BONES),
        "rest": {b: [round(float(v), 4) for v in rest[i]] for i, b in enumerate(HUMANOID_BONES)},
        "hips_pos": [[round(float(H[f, 0]), 4), round(float(H[f, 1] - hips_h), 4), round(float(H[f, 2]), 4)] for f in range(F)],
        "foot": {s: [[round(float(v), 4) for v in clip["targets"][s][f]] for f in range(F)] for s in ("left", "right")},
        "toe": {s: [[round(float(v), 4) for v in toe[s][f]] for f in range(F)] for s in ("left", "right")},
        "contact": {s: [int(bool(v)) for v in clip["contacts"][s]] for s in ("left", "right")},
        "rot": {b: [[round(float(v), 4) for v in Q[f, i]] for f in range(F)] for i, b in enumerate(HUMANOID_BONES)},
    }
    if opts.get("hand_ik"):
        data["hand_ik"] = opts["hand_ik"]
    if opts.get("prop"):
        data["prop"] = opts["prop"]
    if opts.get("sword"):
        data["sword"] = opts["sword"]  # per-frame sword pose; the viewer solves both arms from it
    _validate_motion(data)
    return data


def _validate_motion(data):
    assert data["frames"] > 0, "frames must be > 0"
    assert "hips" in data["rot"], "hips rotation missing"
    assert len(data["hips_pos"]) == data["frames"], "hips_pos length mismatch"
    for b, arr in data["rot"].items():
        assert len(arr) == data["frames"], f"{b} length mismatch"
        for q in arr:
            if not all(math.isfinite(v) for v in q):
                raise ValueError(f"Non-finite quaternion in {data['id']} {b}")
    for p in data["hips_pos"]:
        if not all(math.isfinite(v) for v in p):
            raise ValueError(f"Non-finite hips_pos in {data['id']}")
    for s in ("left", "right"):
        if s in data.get("foot", {}):
            assert len(data["foot"][s]) == data["frames"], "foot length mismatch"
            for p in data["foot"][s]:
                if not all(math.isfinite(v) for v in p):
                    raise ValueError(f"Non-finite foot target in {data['id']}")


# --------------------------------------------------------------------------------------------------
# sources
# --------------------------------------------------------------------------------------------------
def _parse_bvh(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    joints = []
    stack = []
    in_end = False
    i = 0
    while i < len(lines):
        toks = lines[i].strip().split()
        i += 1
        if not toks:
            continue
        kw = toks[0]
        if kw == "MOTION":
            break
        if kw in ("ROOT", "JOINT"):
            parent = stack[-1] if stack else -1
            idx = len(joints)
            joints.append({"name": toks[1], "parent": parent, "offset": [0.0, 0.0, 0.0], "channels": []})
            stack.append(idx)
            in_end = False
        elif kw == "End":
            in_end = True
            stack.append(-1)
        elif kw == "}":
            popped = stack.pop()
            if popped == -1:
                in_end = False
        elif kw == "OFFSET" and stack and not in_end:
            joints[stack[-1]]["offset"] = [float(toks[1]), float(toks[2]), float(toks[3])]
        elif kw == "CHANNELS" and stack and not in_end:
            n = int(toks[1])
            joints[stack[-1]]["channels"] = toks[2:2 + n]

    frame_count = 0
    fps = 30
    frames = []
    while i < len(lines):
        s = lines[i].strip()
        i += 1
        if not s:
            continue
        if s.startswith("Frames:"):
            frame_count = int(s.split(":")[1].strip())
        elif s.startswith("Frame Time:"):
            ft = float(s.split(":")[1].strip())
            fps = max(1, round(1.0 / ft)) if ft > 0 else 30
        else:
            frames.append([float(x) for x in s.split()])
    if frame_count and len(frames) > frame_count:
        frames = frames[:frame_count]
    return joints, fps, frames


def _bvh_local(channels, vals):
    r = np.eye(3)
    pos = np.zeros(3)
    has_pos = False
    for ch, v in zip(channels, vals):
        if ch == "Xposition":
            pos[0] = v
            has_pos = True
        elif ch == "Yposition":
            pos[1] = v
            has_pos = True
        elif ch == "Zposition":
            pos[2] = v
            has_pos = True
        elif ch == "Xrotation":
            r = r @ _rot_x(math.radians(v))
        elif ch == "Yrotation":
            r = r @ _rot_y(math.radians(v))
        elif ch == "Zrotation":
            r = r @ _rot_z(math.radians(v))
    return pos, r, has_pos


def extract_bvh(bvh_path, toe_height=SOMA_TOE_HEIGHT):
    """Kimodo (SOMA skeleton) BVH -> raw clip. The rest pose is a T-pose whose joints all have identity rotation."""
    joints, fps, frames = _parse_bvh(bvh_path)
    if not frames:
        raise ValueError(f"No motion frames in {bvh_path}")
    by_name = {j["name"]: idx for idx, j in enumerate(joints)}
    for need in ("Hips", "LeftToeBase", "RightToeBase"):
        if need not in by_name:
            raise ValueError(f"{need} missing in {bvh_path}")
    ch_off = []
    cur = 0
    for j in joints:
        ch_off.append((cur, len(j["channels"])))
        cur += len(j["channels"])
    scale = 0.01  # cm -> m

    # rest positions relative to the hips; the hips height comes from the legs (toe base at toe_height)
    rest_all = np.zeros((len(joints), 3))
    hips_idx = by_name["Hips"]
    for ji, j in enumerate(joints):
        p = j["parent"]
        if p < 0 or ji == hips_idx:
            rest_all[ji] = 0.0
        else:
            rest_all[ji] = rest_all[p] + np.array(j["offset"]) * scale
    low = min(rest_all[by_name["LeftToeBase"], 1], rest_all[by_name["RightToeBase"], 1])
    rest_all[:, 1] += toe_height - low

    F = len(frames)
    B = len(HUMANOID_BONES)
    D = np.tile(np.eye(3), (F, B, 1, 1))
    H = np.zeros((F, 3))
    src_of = {hb: by_name[sn] for sn, hb in SOMA_TO_HUMANOID.items() if sn in by_name}
    for f, row in enumerate(frames):
        w_rot = [None] * len(joints)
        w_pos = [None] * len(joints)
        for ji, j in enumerate(joints):
            off, cnt = ch_off[ji]
            lpos, lrot, has_pos = _bvh_local(j["channels"], row[off:off + cnt])
            p = j["parent"]
            # a joint with position channels is placed by them; its OFFSET is only the rest position
            base = lpos if (has_pos and p >= 0) else (np.array(j["offset"]) + lpos)
            if p < 0:
                w_rot[ji] = lrot
                w_pos[ji] = base
            else:
                w_rot[ji] = w_rot[p] @ lrot
                w_pos[ji] = w_pos[p] + w_rot[p] @ base
        H[f] = w_pos[hips_idx] * scale
        for b, hb in enumerate(HUMANOID_BONES):
            if hb in src_of:
                D[f, b] = w_rot[src_of[hb]]
            else:
                D[f, b] = D[f, PI_[b]]
    rest = np.zeros((B, 3))
    for b, hb in enumerate(HUMANOID_BONES):
        rest[b] = rest_all[src_of[hb]] if hb in src_of else rest[PI_[b]]
    ankle_h = float(min(rest[BI["leftFoot"], 1], rest[BI["rightFoot"], 1]))
    return {"D": D, "H": H, "rest": rest, "fps": fps, "ankle_h": ankle_h, "toe_h": float(toe_height)}


def _bl_to_gltf_rot(mat4):
    """Orthonormal 3x3 of a Blender Z-up (-Y front) matrix in glTF Y-up (+Z front) axes."""
    m = np.array([[mat4[r][c] for c in range(3)] for r in range(3)], dtype=float)
    m = m / np.linalg.norm(m, axis=0, keepdims=True)
    c = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]])
    return c @ m @ c.T


def _bl_to_gltf_vec(v):
    return np.array([float(v[0]), float(v[2]), -float(v[1])])


def load_lida_tpose(lib_dir):
    """True T-pose of the library skeleton (骨格/bones.json, Blender world matrices in metres)."""
    data = json.loads((Path(lib_dir) / "骨格" / "bones.json").read_text(encoding="utf-8"))
    return {name: np.array(m, dtype=float) for name, m in data["rest_m"].items()}


def extract_fbx_in_blender(fbx_path, tpose):
    """Lida motion-library FBX (54 bones, floor at 0) -> raw clip. Runs inside Blender.

    The FBX files carry no bind pose, so after import the armature's rest pose is the clip's first frame,
    not the T-pose. The deltas are therefore taken against the library's T-pose (tpose), never against
    the imported rest pose.
    """
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(fbx_path), automatic_bone_orientation=False, use_anim=True)
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    act = arm.animation_data and arm.animation_data.action
    if not act:
        raise ValueError(f"No action in {fbx_path}")
    f0, f1 = int(round(act.frame_range[0])), int(round(act.frame_range[1]))
    total = max(1, f1 - f0 + 1)
    fps = int(round(bpy.context.scene.render.fps)) or 30
    bnames = {b.name for b in arm.data.bones}
    src_of = {hb: src for src, hb in LIDA54_TO_HUMANOID.items() if src in bnames and src in tpose}
    if "hips" not in src_of:
        raise ValueError(f"hips missing in {fbx_path}")
    mw = arm.matrix_world
    B = len(HUMANOID_BONES)
    rest_rot_t = {}
    rest = np.zeros((B, 3))
    for b, hb in enumerate(HUMANOID_BONES):
        if hb in src_of:
            m = tpose[src_of[hb]]
            rest_rot_t[hb] = _bl_to_gltf_rot(m).T
            rest[b] = _bl_to_gltf_vec(m[:3, 3])
        else:
            rest[b] = rest[PI_[b]]
    rest -= np.array([rest[0, 0], 0.0, rest[0, 2]])
    D = np.tile(np.eye(3), (total, B, 1, 1))
    H = np.zeros((total, 3))
    for f in range(total):
        bpy.context.scene.frame_set(f0 + f)
        bpy.context.view_layer.update()
        H[f] = _bl_to_gltf_vec((mw @ arm.pose.bones[src_of["hips"]].matrix).translation)
        for b, hb in enumerate(HUMANOID_BONES):
            if hb in src_of:
                w = _bl_to_gltf_rot(mw @ arm.pose.bones[src_of[hb]].matrix)
                D[f, b] = w @ rest_rot_t[hb]  # true delta from the T-pose
            else:
                D[f, b] = D[f, PI_[b]]
    ankle_h = float(min(rest[BI["leftFoot"], 1], rest[BI["rightFoot"], 1]))
    toe_h = float(min(rest[BI["leftToes"], 1], rest[BI["rightToes"], 1]))
    return {"D": D, "H": H, "rest": rest, "fps": fps, "ankle_h": ankle_h, "toe_h": toe_h}


def _find_fbx_by_id(lib_dir, mid):
    action_dir = Path(lib_dir) / "動作別"
    hits = sorted(action_dir.glob(f"*/{mid}_*.fbx"))
    if not hits:
        raise FileNotFoundError(f"FBX not found for {mid} under {action_dir}")
    return hits[0], hits[0].parent.name


def _save_raw(path, raw, category):
    np.savez_compressed(
        path, D=raw["D"].astype(np.float32), H=raw["H"].astype(np.float32), rest=raw["rest"].astype(np.float32),
        fps=raw["fps"], ankle_h=raw["ankle_h"], toe_h=raw["toe_h"], category=category,
    )


def _load_raw(path):
    z = np.load(path, allow_pickle=False)
    return {
        "D": z["D"].astype(float), "H": z["H"].astype(float), "rest": z["rest"].astype(float),
        "fps": int(z["fps"]), "ankle_h": float(z["ankle_h"]), "toe_h": float(z["toe_h"]),
    }, str(z["category"])


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--lib", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--blender", action="store_true", help="read the FBX clips (run inside Blender)")
    ap.add_argument("--cache", type=Path, default=None, help="raw clip cache (default: <out>/_raw)")
    ap.add_argument("--report", type=Path, default=None)
    args = ap.parse_args(argv)

    args.out.mkdir(parents=True, exist_ok=True)
    cache = args.cache or (args.out / "_raw")
    cache.mkdir(parents=True, exist_ok=True)
    index_rows = []
    reports = {}

    def emit(mid, label, cat, source, raw, opts):
        clip, rep = clean_clip(raw, opts)
        data = build_json(clip, mid, label, cat, source, opts)
        out_name = f"{mid}.json"
        (args.out / out_name).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        index_rows.append({
            "id": mid, "name": label, "category": cat, "source": source,
            "fps": data["fps"], "frames": data["frames"], "seconds": round(data["frames"] / data["fps"], 2),
            "loop": data["loop"]["type"], "file": out_name, **({"prop": data["prop"]} if data.get("prop") else {}),
        })
        reports[mid] = rep
        b, a = rep["before"], rep["after"]
        print(
            f"[convert] {mid} {data['frames']}f loop={data['loop']['type']} "
            f"slide {b['slide_avg_cm_s']}->{a['slide_avg_cm_s']} cm/s (max {b['slide_max_cm_s']}->{a['slide_max_cm_s']}) "
            f"toe_low {b['toe_lowest_cm']}->{a['toe_lowest_cm']} cm heel_low {b['heel_lowest_cm']}->{a['heel_lowest_cm']} cm "
            f"jitter {b['jitter']}->{a['jitter']} corr {rep['max_foot_correction_cm']}cm clamp {rep['ik_clamped_frames']}"
        )

    fight_dir = args.lib / "動作別" / "08_格闘・アクション"
    for mid, label, cat, fname, opts in KIMODO_SPECS:
        p = fight_dir / fname
        if not p.is_file():
            raise FileNotFoundError(f"Missing Kimodo BVH: {p}")
        emit(mid, label, cat, "Kimodo", extract_bvh(p), opts)

    for mid, label, opts in CURATED_FBX_SPECS:
        raw_path = cache / f"{mid}.npz"
        if args.blender:
            fbx_path, cat = _find_fbx_by_id(args.lib, mid)
            raw = extract_fbx_in_blender(fbx_path, load_lida_tpose(args.lib))
            _save_raw(raw_path, raw, cat)
        elif raw_path.is_file():
            raw, cat = _load_raw(raw_path)
        else:
            print(f"[convert] {mid}: no raw cache ({raw_path}); run once with Blender and --blender")
            continue
        emit(mid, label, cat, "LidaMotionLib", raw, dict({"arm_relax": 10.0, "shoulder_keep": 0.5}, **opts))

    import pose_motions  # authored pose clips (no source files needed)
    for mid, label, cat, raw, opts in pose_motions.build_all():
        emit(mid, label, cat, "Studio", raw, opts)

    import sword_motions  # authored sword clips; the viewer draws the sword on the right hand
    for mid, label, cat, raw, opts in sword_motions.build_all():
        emit(mid, label, cat, "Studio", raw, opts)

    if len(index_rows) == len(KIMODO_SPECS) + len(CURATED_FBX_SPECS) + len(pose_motions.POSE_SPECS) + len(sword_motions.SWORD_SPECS):
        keep = {r["id"] for r in index_rows}
        for old in args.out.glob("*.json"):
            if old.name != "index.json" and old.stem not in keep and not old.stem.startswith("PROP_"):
                old.unlink()  # clips that are no longer in the selection
    (args.out / "index.json").write_text(
        json.dumps({"version": FORMAT_VERSION, "motions": index_rows}, ensure_ascii=False, indent=2), encoding="utf-8",
    )
    if args.report:
        args.report.write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[convert] wrote index.json ({len(index_rows)} motions)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
