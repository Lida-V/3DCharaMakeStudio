"""Authored sword clips: every clip starts and ends in the same guard stance, so they chain and loop.

A clip is a list of keys. A key gives the frame and what differs from the guard stance: where the grip
of the sword is and where the blade points (both in the upper-chest frame, so the sword follows the
torso), how the torso turns, where the hips and toes go. Hands are solved from the sword: the right
hand holds the grip, the left hand holds the pommel while `two` is 1 and swings free while it is 0.

The viewer draws the sword on the right hand (motion field "prop": "sword") and keeps the left hand on
the grip on bodies of other proportions (hand_ik anchored to the right hand).

Sword in the right hand's T-pose frame: blade toward +Z (thumb side), grip centre 6.1 cm toward the
fingers and 2.7 cm toward the palm from the wrist (the viewer places it from each model's own hand). make_prop() writes the mesh the viewer loads.
"""
import base64
import io
import json
import math
import struct
from pathlib import Path

import numpy as np

import convert_motions as cm
import pose_motions as pm

FPS = 30
_v = pm._v
BI = cm.BI
R = pm.R
SWORD_CATEGORY = "07_剣舞"
GRIP_FWD = 0.061   # wrist -> grip centre along the fingers
GRIP_PALM = 0.027  # ... and toward the palm
LEFT_BACK = 0.085  # the left hand holds this far behind the right hand (pommel)
SHOULDER = {"left": _v(0.111, 0.030, -0.016), "right": _v(-0.111, 0.030, -0.016)}  # in the upper-chest frame
FREE_LEFT = (_v(0.25, -0.33, 0.02), _v(0.25, -0.95, 0.10), _v(-0.90, -0.10, -0.35))  # wrist, fingers, palm


def guard():
    """The guard stance (chudan): right foot forward, sword in front of the belly, tip at throat height."""
    return {
        "yaw": _v(0.0), "hips": _v(0.0, -0.05, 0.0), "hips_rot": _v(10.0, 3.0, 0.0),
        "spine": _v(-3.0, 1.0, 0.0), "chest": _v(-3.0, 1.0, 0.0), "uchest": _v(-4.0, 0.0, 0.0),
        "neck": _v(0.0, 0.0, 0.0), "head": _v(0.0, 2.0, 0.0), "lsh": _v(0.0, 0.0, 0.0), "rsh": _v(0.0, 0.0, 0.0),
        "l_toe": _v(0.115, -0.16), "r_toe": _v(-0.085, 0.20),
        "l_foot": _v(32.0, 6.0, 0.0), "r_foot": _v(4.0, 0.0, 0.0),
        "grip": _v(-0.02, -0.21, 0.30), "blade": _v(0.03, 0.50, 0.86),
        "two": _v(1.0), "free": _v(*FREE_LEFT[0]),
    }


STEP_KEYS = ("l_toe", "r_toe", "l_foot", "r_foot")  # move key to key and stop there (no overshoot)


def _sample(keys, f):
    """All parameters at frame f. Catmull-Rom between keys; feet ease from key to key."""
    frames = [k[0] for k in keys]
    i = max(0, min(len(keys) - 2, int(np.searchsorted(frames, f, side="right") - 1)))
    t0, t1 = frames[i], frames[i + 1]
    u = min(1.0, max(0.0, (f - t0) / float(t1 - t0)))
    out = {}
    for name in keys[0][1]:
        a, b = keys[i][1][name], keys[i + 1][1][name]
        if name in STEP_KEYS:
            s = u * u * (3 - 2 * u)
            out[name] = a + (b - a) * s
            continue
        pa = keys[i - 1] if i > 0 else None
        nb = keys[i + 2] if i + 2 < len(keys) else None
        ma = (b - pa[1][name]) / float(t1 - pa[0]) if pa else np.zeros_like(a)
        mb = (nb[1][name] - a) / float(nb[0] - t0) if nb else np.zeros_like(a)
        h = float(t1 - t0)
        u2, u3 = u * u, u * u * u
        out[name] = (2 * u3 - 3 * u2 + 1) * a + (u3 - 2 * u2 + u) * h * ma + (-2 * u3 + 3 * u2) * b + (u3 - u2) * h * mb
    return out, i, u


def _hands(q):
    """Sword -> the two hand entries of a pose description (upper-chest frame)."""
    g = q["grip"]
    b = cm._unit(q["blade"])
    down = _v(0.0, -0.3, 0.0)

    def knuckles(target, side):
        h = cm._unit(target - SHOULDER[side]) + down
        f = h - np.dot(h, b) * b
        if np.linalg.norm(f) < 1e-3:
            f = down - np.dot(down, b) * b
        return cm._unit(f)

    fr = knuckles(g, "right")
    pr = np.cross(b, fr)
    wr = g - GRIP_FWD * fr - GRIP_PALM * pr
    gl = g - LEFT_BACK * b
    fl = knuckles(gl, "left")
    pl = np.cross(fl, b)
    wl = gl - GRIP_FWD * fl - GRIP_PALM * pl
    two = float(min(1.0, max(0.0, q["two"][0])))
    two = two * two * (3 - 2 * two)
    free_w, free_f, free_p = q["free"], FREE_LEFT[1], FREE_LEFT[2]
    wl = free_w + (wl - free_w) * two
    fl = cm._unit(cm._unit(free_f) * (1 - two) + fl * two)
    pl = cm._unit(cm._unit(free_p) * (1 - two) + pl * two)
    return (
        ("upperChest", wl, fl, pl, _v(0.7, -0.6, -0.4)),
        ("upperChest", wr, fr, pr, _v(-0.7, -0.6, -0.4)),
        two,
    )


def build(keys_in):
    base = guard()
    keys = []
    for f, ch in keys_in:
        k = dict(base)
        for name, val in ch.items():
            k[name] = _v(*np.atleast_1d(np.asarray(val, dtype=float)))
        keys.append((f, k))
    total = keys[-1][0] + 1
    Ds, Hs = [], []
    shape_w = {"left": [], "right": []}
    sword = {"ref_arm": 0.419, "ref_mid": [0.0, 0.030, -0.016], "back": LEFT_BACK, "grip": [], "blade": [], "two": []}
    miss = 0.0
    for f in range(total):
        q, i, u = _sample(keys, f)
        t = f / FPS
        br = math.sin(2 * math.pi * t / 3.2)
        p = {
            "yaw": float(q["yaw"][0]), "hips": q["hips"] + _v(0.0, 0.002 * br, 0.0), "hips_rot": q["hips_rot"],
            "spine": q["spine"], "chest": q["chest"] + _v(0.0, -0.8 * br, 0.0), "uchest": q["uchest"] + _v(0.0, -0.4 * br, 0.0),
            "neck": q["neck"], "head": q["head"], "lsh": q["lsh"], "rsh": q["rsh"],
            "l_toe": q["l_toe"], "r_toe": q["r_toe"], "l_foot": q["l_foot"], "r_foot": q["r_foot"],
        }
        for s in ("l", "r"):  # a foot that changes place is lifted on the way
            a, b = keys[i][1][s + "_toe"], keys[i + 1][1][s + "_toe"]
            p[s + "_lift"] = 0.05 * math.sin(math.pi * u) * min(1.0, float(np.linalg.norm(b - a)) / 0.08)
        p["l_hand"], p["r_hand"], two = _hands(q)
        D, hips = pm.solve(p)
        P = cm.fk(D[None], hips[None], R)[0]
        uc = BI["upperChest"]
        for side, key in (("right", "r_hand"), ("left", "l_hand")):
            want = P[uc] + D[uc] @ p[key][1]
            m = float(np.linalg.norm(P[BI[side + "Hand"]] - want))
            if side == "right" or two > 0.9:
                miss = max(miss, m)
        sword["grip"].append([round(float(v), 4) for v in q["grip"]])
        sword["blade"].append([round(float(v), 4) for v in cm._unit(q["blade"])])
        sword["two"].append(round(two, 3))
        shape_w["left"].append(round(two, 3))
        shape_w["right"].append(1.0)
        Ds.append(D)
        Hs.append(hips)
    raw = {"D": np.array(Ds), "H": np.array(Hs), "rest": R.copy(), "fps": FPS, "ankle_h": pm.ANKLE_H, "toe_h": pm.TOE_H}
    opts = {
        "loop": "closed", "leg_twist": False, "hands": ["grip", "grip"], "hand_weight": shape_w,
        "prop": "sword", "sword": sword,
    }
    return raw, opts, miss


# --------------------------------------------------------------------------------------------------
# the clips (frame, changes from the guard stance)
# --------------------------------------------------------------------------------------------------
def clip_guard():
    return [
        (0, {}),
        (48, {"grip": (-0.02, -0.20, 0.31), "blade": (0.02, 0.53, 0.85), "hips": (0.004, -0.056, 0.004)}),
        (96, {}),
    ]


def clip_cut_down():
    """Raise overhead, step in and cut straight down."""
    low = {"grip": (0.0, -0.22, 0.33), "blade": (0.0, -0.30, 0.95), "hips": (0.0, -0.13, 0.17), "chest": (-3.0, 15.0, 0.0),
           "r_toe": (-0.085, 0.44), "l_foot": (32.0, 26.0, 0.0), "head": (0.0, -8.0, 0.0)}
    return [
        (0, {}), (8, {}),
        (22, {"grip": (0.0, 0.33, 0.02), "blade": (0.0, 0.45, -0.89), "chest": (-3.0, -7.0, 0.0), "hips": (0.0, -0.04, -0.03),
              "head": (0.0, 3.0, 0.0)}),
        (27, {"grip": (0.0, 0.35, 0.10), "blade": (0.0, 0.95, -0.30), "chest": (-3.0, -4.0, 0.0), "hips": (0.0, -0.05, 0.02),
              "r_toe": (-0.085, 0.30)}),
        (31, {"grip": (0.0, 0.15, 0.32), "blade": (0.0, 0.62, 0.78), "chest": (-3.0, 6.0, 0.0), "hips": (0.0, -0.09, 0.12),
              "r_toe": (-0.085, 0.44), "l_foot": (32.0, 18.0, 0.0)}),
        (34, dict(low, grip=(0.0, -0.14, 0.35), blade=(0.0, -0.05, 1.0), hips=(0.0, -0.12, 0.17))),
        (37, low),
        (52, dict(low, grip=(0.0, -0.215, 0.33), hips=(0.0, -0.125, 0.165))),
        (72, {}), (86, {}),
    ]


def clip_kesa():
    """Diagonal cut from the right shoulder, turn the blade over, diagonal cut from the left shoulder."""
    return [
        (0, {}), (6, {}),
        (18, {"grip": (-0.13, 0.24, 0.03), "blade": (-0.35, 0.75, -0.56), "uchest": (-20.0, -3.0, 0.0), "hips_rot": (2.0, 3.0, 0.0),
              "hips": (0.0, -0.05, -0.02)}),
        (23, {"grip": (-0.05, 0.16, 0.29), "blade": (-0.30, 0.75, 0.59), "uchest": (-8.0, 2.0, 0.0), "r_toe": (-0.085, 0.30),
              "hips": (0.0, -0.07, 0.05)}),
        (26, {"grip": (0.07, -0.10, 0.33), "blade": (0.45, -0.05, 0.89), "uchest": (12.0, 8.0, 0.0), "hips": (0.0, -0.10, 0.10),
              "r_toe": (-0.085, 0.36), "hips_rot": (16.0, 4.0, 0.0)}),
        (29, {"grip": (0.12, -0.23, 0.24), "blade": (0.70, -0.45, 0.55), "uchest": (20.0, 10.0, 0.0), "hips": (0.0, -0.11, 0.11),
              "r_toe": (-0.085, 0.36), "hips_rot": (18.0, 4.0, 0.0)}),
        (38, {"grip": (0.12, 0.23, 0.04), "blade": (0.40, 0.75, -0.53), "uchest": (20.0, -3.0, 0.0), "hips": (0.0, -0.06, 0.08),
              "r_toe": (-0.085, 0.36), "hips_rot": (18.0, 3.0, 0.0)}),
        (43, {"grip": (0.03, 0.14, 0.29), "blade": (0.30, 0.72, 0.62), "uchest": (8.0, 2.0, 0.0), "hips": (0.0, -0.08, 0.10),
              "r_toe": (-0.085, 0.36)}),
        (46, {"grip": (-0.09, -0.10, 0.33), "blade": (-0.45, -0.05, 0.89), "uchest": (-12.0, 8.0, 0.0), "hips": (0.0, -0.11, 0.12),
              "r_toe": (-0.085, 0.36), "hips_rot": (4.0, 4.0, 0.0)}),
        (49, {"grip": (-0.14, -0.23, 0.23), "blade": (-0.72, -0.45, 0.52), "uchest": (-20.0, 10.0, 0.0), "hips": (0.0, -0.12, 0.12),
              "r_toe": (-0.085, 0.36), "hips_rot": (2.0, 4.0, 0.0)}),
        (62, {"grip": (-0.14, -0.225, 0.23), "blade": (-0.72, -0.46, 0.52), "uchest": (-19.0, 10.0, 0.0), "hips": (0.0, -0.115, 0.12),
              "r_toe": (-0.085, 0.36), "hips_rot": (2.0, 4.0, 0.0)}),
        (82, {}), (94, {}),
    ]


def clip_sweep():
    """Draw the sword to the left hip with both hands, then sweep flat to the right with one hand."""
    end = {"grip": (-0.33, -0.02, 0.08), "blade": (-0.95, 0.12, -0.28), "uchest": (-34.0, 2.0, 0.0), "hips_rot": (-8.0, 3.0, 0.0),
           "hips": (0.0, -0.09, 0.12), "r_toe": (-0.085, 0.38), "two": (0.0,), "free": (0.30, -0.14, 0.10), "head": (14.0, 2.0, 0.0)}
    return [
        (0, {}), (6, {}),
        (20, {"grip": (0.15, -0.03, 0.16), "blade": (0.85, 0.25, -0.46), "uchest": (26.0, 0.0, 0.0), "hips_rot": (24.0, 3.0, 0.0),
              "hips": (0.0, -0.07, -0.02), "head": (-12.0, 2.0, 0.0)}),
        (25, {"grip": (0.06, -0.04, 0.32), "blade": (0.75, 0.10, 0.65), "uchest": (12.0, 2.0, 0.0), "hips_rot": (16.0, 3.0, 0.0),
              "hips": (0.0, -0.08, 0.05), "r_toe": (-0.085, 0.30), "two": (0.6,)}),
        (28, {"grip": (-0.13, -0.04, 0.35), "blade": (-0.25, 0.05, 0.97), "uchest": (-12.0, 3.0, 0.0), "hips_rot": (2.0, 3.0, 0.0),
              "hips": (0.0, -0.09, 0.11), "r_toe": (-0.085, 0.38), "two": (0.0,), "free": (0.28, -0.20, 0.08)}),
        (31, dict(end, grip=(-0.29, -0.03, 0.20), blade=(-0.92, 0.08, 0.38), uchest=(-28.0, 2.0, 0.0))),
        (34, end),
        (48, dict(end, grip=(-0.325, -0.025, 0.085))),
        (62, {"grip": (-0.10, -0.16, 0.26), "blade": (-0.30, 0.45, 0.84), "two": (0.5,), "free": (0.22, -0.25, 0.12)}),
        (72, {}), (84, {}),
    ]


def clip_thrust():
    """Pull the sword back to the right hip and thrust with a deep step."""
    out = {"grip": (0.0, -0.04, 0.385), "blade": (0.0, 0.07, 1.0), "hips": (0.0, -0.13, 0.20), "chest": (-3.0, 12.0, 0.0),
           "uchest": (6.0, 2.0, 0.0), "r_toe": (-0.085, 0.50), "l_foot": (32.0, 30.0, 0.0), "head": (0.0, -6.0, 0.0)}
    return [
        (0, {}), (6, {}),
        (18, {"grip": (-0.11, -0.17, 0.13), "blade": (0.06, 0.12, 0.99), "hips": (0.0, -0.07, -0.05), "uchest": (-12.0, 0.0, 0.0),
              "hips_rot": (2.0, 3.0, 0.0)}),
        (22, {"grip": (-0.05, -0.10, 0.28), "blade": (0.03, 0.09, 1.0), "hips": (0.0, -0.10, 0.08), "r_toe": (-0.085, 0.36),
              "uchest": (0.0, 2.0, 0.0)}),
        (25, out),
        (40, dict(out, grip=(0.0, -0.045, 0.38), hips=(0.0, -0.125, 0.195))),
        (60, {}), (72, {}),
    ]


SWORD_SPECS = [
    ("S001", "剣の構え（中段）", clip_guard),
    ("S002", "正面斬り（振りかぶって斬り下ろす）", clip_cut_down),
    ("S003", "袈裟斬り 二連", clip_kesa),
    ("S004", "横薙ぎ（片手）", clip_sweep),
    ("S005", "突き", clip_thrust),
]


def build_all(verbose=True):
    out = []
    for mid, label, fn in SWORD_SPECS:
        raw, opts, miss = build(fn())
        if verbose:
            print(f"[sword] {mid} {label}: frames {raw['D'].shape[0]}, hand off the grip by up to {miss * 1000:.1f} mm")
        out.append((mid, label, SWORD_CATEGORY, raw, opts))
    return out


# --------------------------------------------------------------------------------------------------
# the sword mesh the viewer draws
# --------------------------------------------------------------------------------------------------
def make_prop(glb_path, out_path, grip_y=0.82, tex_size=1024):
    """GLB of a sword standing tip-down -> PROP_sword.json: origin at the grip centre, +Y toward the tip,
    blade width along Z. Binary data is base64 (float32 positions/normals/uvs, uint32 indices, JPEG)."""
    from PIL import Image

    blob = Path(glb_path).read_bytes()
    n = struct.unpack("<I", blob[12:16])[0]
    gltf = json.loads(blob[20:20 + n])
    binc = blob[20 + n + 8:]

    def acc(idx):
        a = gltf["accessors"][idx]
        bv = gltf["bufferViews"][a["bufferView"]]
        comp = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a["componentType"]]
        width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[a["type"]]
        arr = np.frombuffer(binc, dtype=comp, count=a["count"] * width, offset=bv.get("byteOffset", 0) + a.get("byteOffset", 0))
        return arr.reshape(-1, width) if width > 1 else arr

    prim = gltf["meshes"][0]["primitives"][0]
    P = acc(prim["attributes"]["POSITION"]).astype(np.float64)
    N = acc(prim["attributes"]["NORMAL"]).astype(np.float64)
    UV = acc(prim["attributes"]["TEXCOORD_0"]).astype(np.float32)
    I = acc(prim["indices"]).astype(np.uint32)
    blade = P[P[:, 1] < grip_y - 0.25]
    cx, cz = float(np.median(blade[:, 0])), float(np.median(blade[:, 2]))
    # half turn about X: the tip (low Y in the file) goes to +Y, handedness is kept
    P2 = np.stack([P[:, 0] - cx, -(P[:, 1] - grip_y), -(P[:, 2] - cz)], axis=1).astype(np.float32)
    N2 = np.stack([N[:, 0], -N[:, 1], -N[:, 2]], axis=1).astype(np.float32)
    mat = gltf["materials"][prim["material"]]
    src = gltf["textures"][mat["pbrMetallicRoughness"]["baseColorTexture"]["index"]]["source"]
    bv = gltf["bufferViews"][gltf["images"][src]["bufferView"]]
    img = Image.open(io.BytesIO(binc[bv.get("byteOffset", 0):bv.get("byteOffset", 0) + bv["byteLength"]])).convert("RGB")
    img.thumbnail((tex_size, tex_size))
    jpg = io.BytesIO()
    img.save(jpg, "JPEG", quality=88)
    b64 = lambda b: base64.b64encode(b).decode("ascii")  # noqa: E731
    data = {
        "id": "PROP_sword", "kind": "prop", "name": "sword", "hand": "right",
        "grip": [-GRIP_FWD, -GRIP_PALM, 0.0], "ref_arm": 0.419,
        "verts": int(P2.shape[0]), "tris": int(I.shape[0] // 3),
        "length": round(float(P2[:, 1].max()), 4),
        "pos": b64(P2.tobytes()), "norm": b64(N2.tobytes()), "uv": b64(UV.tobytes()), "idx": b64(I.tobytes()),
        "tex": b64(jpg.getvalue()), "tex_mime": "image/jpeg",
    }
    Path(out_path).write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    return data


if __name__ == "__main__":
    import sys

    if len(sys.argv) >= 4 and sys.argv[1] == "prop":
        d = make_prop(sys.argv[2], sys.argv[3])
        print(f"[sword] prop: {d['verts']} verts, {d['tris']} tris, blade tip at {d['length']} m -> {sys.argv[3]}")
    else:
        build_all()
