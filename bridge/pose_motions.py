"""Authored pose clips: stand -> strike a pose -> hold (breathing, small sway) -> back to standing.

A pose is written as numbers (where the hips are, how the torso turns, where the hands and toes go) and
solved per frame with two-bone IK, so feet stay planted and hands stay on the face or the hip while the
body moves. The result uses the same raw-clip form as the captured clips and goes through the same
foot pinning in convert_motions.clean_clip.

Axes: +X = the character's left, +Y = up, +Z = the character's front. Angles are degrees.
Euler order: yaw (turn left +), pitch (bend forward +), roll (lean to the character's right +).
"""
import math

import numpy as np

import convert_motions as cm

FPS = 30

# T-pose joint positions of the library skeleton (metres, floor at 0)
REST = {
    "hips": (0.0000, 0.9114, 0.0000),
    "spine": (0.0000, 1.0300, 0.0015),
    "chest": (0.0000, 1.1113, -0.0035),
    "upperChest": (0.0000, 1.2040, -0.0259),
    "neck": (0.0000, 1.2820, -0.0340),
    "head": (0.0000, 1.3580, -0.0505),
    "leftShoulder": (0.0180, 1.2650, -0.0220),
    "leftUpperArm": (0.1113, 1.2337, -0.0419),
    "leftLowerArm": (0.3574, 1.2337, -0.0419),
    "leftHand": (0.5303, 1.2337, -0.0419),
    "rightShoulder": (-0.0180, 1.2650, -0.0220),
    "rightUpperArm": (-0.1113, 1.2337, -0.0419),
    "rightLowerArm": (-0.3574, 1.2337, -0.0419),
    "rightHand": (-0.5303, 1.2337, -0.0419),
    "leftUpperLeg": (0.0765, 0.8814, 0.0000),
    "leftLowerLeg": (0.0595, 0.5050, -0.0178),
    "leftFoot": (0.0488, 0.1050, -0.0183),
    "leftToes": (0.0462, 0.0598, 0.0146),
    "rightUpperLeg": (-0.0765, 0.8814, 0.0000),
    "rightLowerLeg": (-0.0595, 0.5050, -0.0178),
    "rightFoot": (-0.0488, 0.1050, -0.0183),
    "rightToes": (-0.0462, 0.0598, 0.0146),
}
ANKLE_H = 0.105
TOE_H = 0.0598
R = np.array([REST[b] for b in cm.HUMANOID_BONES], dtype=float)
BI = cm.BI
Z = np.array([0.0, 0.0, 1.0])


def eul(yaw=0.0, pitch=0.0, roll=0.0):
    return cm._rot_y(math.radians(yaw)) @ cm._rot_x(math.radians(pitch)) @ cm._rot_z(math.radians(roll))


def _v(*a):
    return np.array(a, dtype=float)


# --------------------------------------------------------------------------------------------------
# pose description
# --------------------------------------------------------------------------------------------------
def stand():
    """Relaxed standing pose. Every other pose is written as changes to a copy of this."""
    return {
        "yaw": 0.0,                         # body turn about the vertical axis
        "hips": _v(0.0, 0.0, 0.0),          # hips shift in the body frame (x, height change, z)
        "hips_rot": _v(0.0, 0.0, 0.0),      # yaw, pitch, roll on top of "yaw"
        "spine": _v(0.0, 1.0, 0.0), "chest": _v(0.0, 1.0, 0.0), "uchest": _v(0.0, 0.0, 0.0),
        "neck": _v(0.0, 0.0, 0.0), "head": _v(0.0, 0.0, 0.0),
        "lsh": _v(0.0, 0.0, 0.0), "rsh": _v(0.0, 0.0, 0.0),
        # hands: reference bone, offset in that bone's frame, fingers direction, palm direction (same frame), elbow pull
        "l_hand": ("upperChest", _v(0.215, -0.405, 0.075), _v(0.10, -0.99, 0.10), _v(-0.95, -0.05, -0.3), _v(0.5, 0.0, -1.0)),
        "r_hand": ("upperChest", _v(-0.215, -0.405, 0.075), _v(-0.10, -0.99, 0.10), _v(0.95, -0.05, -0.3), _v(-0.5, 0.0, -1.0)),
        # toes on the ground in the body frame (x, z), foot turn (out +), heel lift (degrees), knee turn (out +)
        "l_toe": _v(0.085, 0.045), "r_toe": _v(-0.085, 0.045),
        "l_foot": _v(8.0, 0.0, 0.0), "r_foot": _v(8.0, 0.0, 0.0),
        "l_shape": 0.0, "r_shape": 0.0,      # how far the hand goes from relaxed to the clip's hand shape (0..1)
    }


def solve(p):
    """Pose description -> (D world deltas (B,3,3), hips position (3,))."""
    B = len(cm.HUMANOID_BONES)
    D = np.tile(np.eye(3), (B, 1, 1))
    body = cm._rot_y(math.radians(p["yaw"]))
    D[BI["hips"]] = body @ eul(*p["hips_rot"])
    for name, key, parent in (
        ("spine", "spine", "hips"), ("chest", "chest", "spine"), ("upperChest", "uchest", "chest"),
        ("neck", "neck", "upperChest"), ("head", "head", "neck"),
        ("leftShoulder", "lsh", "upperChest"), ("rightShoulder", "rsh", "upperChest"),
    ):
        D[BI[name]] = D[BI[parent]] @ eul(*p[key])
    hips = body @ p["hips"] + _v(0.0, R[BI["hips"], 1], 0.0)
    pos = {"hips": hips}
    for name in ("spine", "chest", "upperChest", "neck", "head", "leftShoulder", "rightShoulder"):
        par = cm.HUMANOID_PARENT[name]
        pos[name] = pos[par] + D[BI[par]] @ (R[BI[name]] - R[BI[par]])

    for side, sign in (("left", 1.0), ("right", -1.0)):
        s = side[0]
        e = _v(sign, 0.0, 0.0)
        iu, il, ih = BI[side + "UpperArm"], BI[side + "LowerArm"], BI[side + "Hand"]
        sh = BI[side + "Shoulder"]
        S = pos[side + "Shoulder"] + D[sh] @ (R[iu] - R[sh])
        ref, off, fingers, palm, pull = p[s + "_hand"]
        Dr = D[BI[ref]]
        T = pos[ref] + Dr @ off
        la = float(np.linalg.norm(R[il] - R[iu]))
        lb = float(np.linalg.norm(R[ih] - R[il]))
        t = T - S
        d = float(np.linalg.norm(t))
        d = min(max(d, abs(la - lb) + 1e-3), (la + lb) * 0.985)
        tdir = cm._unit(t)
        u = D[BI["upperChest"]] @ pull
        u = cm._unit(u - np.dot(u, tdir) * tdir)
        cos_a = min(1.0, max(-1.0, (la * la + d * d - lb * lb) / (2 * la * d)))
        elbow = S + tdir * la * cos_a + u * la * math.sqrt(max(0.0, 1 - cos_a * cos_a))
        wrist = S + tdir * d
        a_dir = cm._unit(elbow - S)
        b_dir = cm._unit(wrist - elbow)
        bend = b_dir - np.dot(b_dir, a_dir) * a_dir
        if np.linalg.norm(bend) < 1e-4:
            bend = -u
        rest_f = cm._frame(e, Z)
        up_f = cm._frame(a_dir, bend)
        D[iu] = up_f @ rest_f.T
        hinge = up_f[:, 2]
        D[il] = cm._frame(b_dir, np.cross(hinge, b_dir)) @ rest_f.T
        D[ih] = cm._frame(Dr @ fingers, Dr @ palm) @ cm._frame(e, _v(0.0, -1.0, 0.0)).T

    for side, sign in (("left", 1.0), ("right", -1.0)):
        s = side[0]
        iu, il, ifo, ito = BI[side + "UpperLeg"], BI[side + "LowerLeg"], BI[side + "Foot"], BI[side + "Toes"]
        turn, heel, knee_turn = p[s + "_foot"]
        foot_yaw = cm._rot_y(math.radians(p["yaw"] + sign * turn))
        D[ito] = foot_yaw
        D[ifo] = foot_yaw @ cm._rot_x(math.radians(heel))
        toe = body @ _v(p[s + "_toe"][0], 0.0, p[s + "_toe"][1]) + _v(0.0, TOE_H + float(p.get(s + "_lift", 0.0)), 0.0)
        ankle = toe - D[ifo] @ (R[ito] - R[ifo])
        ankle[1] = max(ankle[1], ANKLE_H)
        Hj = hips + D[BI["hips"]] @ (R[iu] - R[BI["hips"]])
        la = float(np.linalg.norm(R[il] - R[iu]))
        lb = float(np.linalg.norm(R[ifo] - R[il]))
        t = ankle - Hj
        d = float(np.linalg.norm(t))
        d = min(max(d, abs(la - lb) + 1e-3), (la + lb) * 0.997)
        tdir = cm._unit(t)
        fwd = cm._rot_y(math.radians(p["yaw"] + sign * (turn * 0.6 + knee_turn))) @ Z
        u = cm._unit(fwd - np.dot(fwd, tdir) * tdir)
        cos_a = min(1.0, max(-1.0, (la * la + d * d - lb * lb) / (2 * la * d)))
        knee = Hj + tdir * la * cos_a + u * la * math.sqrt(max(0.0, 1 - cos_a * cos_a))
        ank = Hj + tdir * d
        D[iu] = cm._frame(knee - Hj, u) @ cm._frame(R[il] - R[iu], Z).T
        D[il] = cm._frame(ank - knee, u) @ cm._frame(R[ifo] - R[il], Z).T
    return D, hips


# --------------------------------------------------------------------------------------------------
# blending pose descriptions over time
# --------------------------------------------------------------------------------------------------
GROUP = {  # which part moves when: frames of delay after the hips start
    "yaw": 0, "hips": 0, "hips_rot": 0, "l_toe": 0, "r_toe": 0, "l_foot": 0, "r_foot": 0,
    "spine": 1, "chest": 2, "uchest": 3, "lsh": 3, "rsh": 3,
    "l_hand": 3, "r_hand": 4, "neck": 5, "head": 6, "l_shape": 6, "r_shape": 7,
}


def _ease(x, over=0.0):
    """Smooth 0..1; over > 0 swings a little past 1 before settling (follow-through)."""
    x = min(1.0, max(0.0, x))
    s = x * x * (3.0 - 2.0 * x)
    if over > 0.0:
        s += over * math.sin(math.pi * x) * x * (1.0 - x) * 4.0 * (1.0 if x > 0.5 else 0.3)
    return s


def mix(a, b, w_of_key):
    """Blend two pose descriptions; w_of_key(key) gives that part's weight."""
    out = {}
    for k in a:
        w = w_of_key(k)
        if k in ("l_hand", "r_hand"):
            ra, oa, fa, pa, ua = a[k]
            rb, ob, fb, pb, ub = b[k]
            if w >= 0.999:
                out[k] = b[k]
            elif w <= 0.001:
                out[k] = a[k]
            elif ra == rb:
                out[k] = (ra, oa + (ob - oa) * w, fa + (fb - fa) * w, pa + (pb - pa) * w, ua + (ub - ua) * w)
            else:
                out[k] = ("__mix__", a[k], b[k], w)
        else:
            out[k] = a[k] + (b[k] - a[k]) * w
    return out


def _resolve_mixed_hands(p):
    """Hands whose two poses hang on different bones: blend the solved world targets."""
    if not any(isinstance(p[k], tuple) and p[k][0] == "__mix__" for k in ("l_hand", "r_hand")):
        return p
    q = dict(p)
    # torso of this frame
    tmp = dict(p)
    for k in ("l_hand", "r_hand"):
        if tmp[k][0] == "__mix__":
            tmp[k] = tmp[k][1]
    D, hips = solve(tmp)
    pos = {"hips": hips}
    for name in ("spine", "chest", "upperChest", "neck", "head"):
        par = cm.HUMANOID_PARENT[name]
        pos[name] = pos[par] + D[BI[par]] @ (R[BI[name]] - R[BI[par]])
    uc = BI["upperChest"]
    for k in ("l_hand", "r_hand"):
        if p[k][0] != "__mix__":
            continue
        _, a, b, w = p[k]
        res = []
        for ref, off, fingers, palm, pull in (a, b):
            Dr = D[BI[ref]]
            res.append((pos[ref] + Dr @ off, Dr @ fingers, Dr @ palm, pull))
        T = res[0][0] + (res[1][0] - res[0][0]) * w
        f = cm._unit(res[0][1]) * (1 - w) + cm._unit(res[1][1]) * w
        n = cm._unit(res[0][2]) * (1 - w) + cm._unit(res[1][2]) * w
        pull = res[0][3] + (res[1][3] - res[0][3]) * w
        # arc the hand a little forward so it does not pass through the body
        T = T + D[uc] @ _v(0.0, 0.0, 0.10) * math.sin(math.pi * w)
        q[k] = ("upperChest", D[uc].T @ (T - pos["upperChest"]), D[uc].T @ f, D[uc].T @ n, pull)
    return q


def build_clip(pose, life=None, stand_in=10, go=24, hold=110, back=22, stand_out=8, shapes=("relax", "relax")):
    """stand -> pose -> hold -> stand. life(t_sec, w_pose, p) may add motion to a frame's description."""
    base = stand()
    total = stand_in + go + hold + back + stand_out
    Ds, Hs, shape_w = [], [], {"left": [], "right": []}
    # hands that rest on the body (cheek, hip): where the hand is in that bone's frame, so the viewer can
    # put the hand on the same spot of a body with other proportions
    anchors = {side: pose[side[0] + "_hand"][0] for side in ("left", "right")}
    hand_ik = {side: {"bone": anchors[side], "off": [], "w": []} for side in ("left", "right") if anchors[side] in ("head", "hips")}
    for f in range(total):
        def w_of(k, f=f):
            delay = GROUP.get(k, 0)
            over = 0.10 if k in ("l_hand", "r_hand", "head", "neck") else 0.04
            if f < stand_in + go + hold:
                return _ease((f - stand_in - delay) / max(1.0, go - 6.0), over)
            return 1.0 - _ease((f - (stand_in + go + hold) - delay * 0.6) / max(1.0, back - 4.0), 0.0)
        p = mix(base, pose, w_of)
        for s_ in ("l", "r"):  # a foot that changes place is lifted on the way, not dragged
            dist = float(np.linalg.norm(pose[s_ + "_toe"] - base[s_ + "_toe"]))
            wt = min(1.0, max(0.0, w_of(s_ + "_toe")))
            p[s_ + "_lift"] = 0.04 * math.sin(math.pi * wt) * min(1.0, dist / 0.08)
        t = f / FPS
        w_pose = w_of("hips")
        # alive while standing or holding: breathing and a slow sway
        br = math.sin(2 * math.pi * t / 3.4)
        p["chest"] = p["chest"] + _v(0.0, -0.9 * br, 0.0)
        p["uchest"] = p["uchest"] + _v(0.0, -0.5 * br, 0.0)
        p["lsh"] = p["lsh"] + _v(0.0, 0.0, -0.7 * br)
        p["rsh"] = p["rsh"] + _v(0.0, 0.0, 0.7 * br)
        p["hips"] = p["hips"] + _v(0.004 * math.sin(2 * math.pi * t / 5.3), 0.0015 * br, 0.0)
        p["head"] = p["head"] + _v(0.6 * math.sin(2 * math.pi * t / 4.1), 0.5 * br, 0.0)
        if life:
            life(t - (stand_in + go) / FPS, w_pose, p)
        p = _resolve_mixed_hands(p)
        D, hips = solve(p)
        Ds.append(D)
        Hs.append(hips)
        if hand_ik:
            P = cm.fk(D[None], hips[None], R)[0]
            for side, rec in hand_ik.items():
                a = BI[rec["bone"]]
                off = D[a].T @ (P[BI[side + "Hand"]] - P[a])
                rec["off"].append([round(float(v), 4) for v in off])
                rec["w"].append(round(float(min(1.0, max(0.0, w_of(side[0] + "_hand")))), 3))
        shape_w["left"].append(round(float(min(1.0, max(0.0, p["l_shape"]))), 3))
        shape_w["right"].append(round(float(min(1.0, max(0.0, p["r_shape"]))), 3))
    raw = {"D": np.array(Ds), "H": np.array(Hs), "rest": R.copy(), "fps": FPS, "ankle_h": ANKLE_H, "toe_h": TOE_H}
    return raw, {"loop": "closed", "leg_twist": False, "hands": list(shapes), "hand_weight": shape_w, "hand_ik": hand_ik}


# --------------------------------------------------------------------------------------------------
# the poses
# --------------------------------------------------------------------------------------------------
def pose_look_back():
    """Standing side-on with a hand on the hip, looking back over the shoulder at the camera."""
    p = stand()
    p["yaw"] = -108.0
    p["hips"] = _v(-0.035, -0.012, 0.0)
    p["hips_rot"] = _v(0.0, -2.0, -7.0)
    p["spine"] = _v(9.0, -3.0, 4.0)
    p["chest"] = _v(10.0, -3.0, 3.0)
    p["uchest"] = _v(9.0, -2.0, 1.0)
    p["neck"] = _v(22.0, 2.0, -3.0)
    p["head"] = _v(30.0, 4.0, -6.0)
    p["lsh"] = _v(0.0, 0.0, -4.0)
    p["l_hand"] = ("hips", _v(0.118, 0.105, 0.015), _v(-0.25, -0.55, 0.80), _v(-0.90, 0.30, -0.30), _v(0.75, 0.05, -1.0))
    p["r_hand"] = ("upperChest", _v(-0.20, -0.40, 0.12), _v(-0.10, -0.98, 0.15), _v(0.90, -0.05, -0.40), _v(-0.4, 0.0, -1.0))
    p["r_toe"] = _v(-0.07, 0.03)
    p["r_foot"] = _v(6.0, 0.0, 0.0)
    p["l_toe"] = _v(-0.01, 0.17)
    p["l_foot"] = _v(-6.0, 34.0, -18.0)
    return p


def pose_squat():
    """Deep squat seen from the side, both hands on the cheeks, face turned to the camera."""
    p = stand()
    p["yaw"] = 62.0
    # thighs stay near level and the torso stays fairly upright: lower hips or a deeper bow push the
    # knees into the chest (see torso_clearance)
    p["hips"] = _v(0.0, -0.475, -0.175)
    p["hips_rot"] = _v(0.0, 11.0, 0.0)
    p["spine"] = _v(-4.0, 4.0, 0.0)
    p["chest"] = _v(-5.0, 3.0, 0.0)
    p["uchest"] = _v(-5.0, 2.0, 0.0)
    p["neck"] = _v(-20.0, -14.0, 3.0)
    p["head"] = _v(-28.0, -16.0, 7.0)
    p["lsh"] = _v(0.0, 0.0, -8.0)
    p["rsh"] = _v(0.0, 0.0, 8.0)
    p["l_hand"] = ("head", _v(0.070, 0.022, 0.078), _v(0.06, 0.97, -0.20), _v(-0.92, 0.0, -0.38), _v(0.25, -1.0, 0.35))
    p["r_hand"] = ("head", _v(-0.070, 0.022, 0.078), _v(-0.06, 0.97, -0.20), _v(0.92, 0.0, -0.38), _v(-0.25, -1.0, 0.35))
    p["l_toe"] = _v(0.085, 0.10)
    p["r_toe"] = _v(-0.085, 0.10)
    p["l_foot"] = _v(6.0, 30.0, -6.0)
    p["r_foot"] = _v(6.0, 30.0, -6.0)
    p["l_shape"] = 1.0
    p["r_shape"] = 1.0
    return p


def pose_peace():
    """Front view: one hand on the hip, the other making a peace sign beside the face, legs crossed."""
    p = stand()
    p["yaw"] = -8.0
    p["hips"] = _v(-0.045, -0.012, 0.0)
    p["hips_rot"] = _v(4.0, -3.0, 8.0)
    p["spine"] = _v(2.0, -2.0, -5.0)
    p["chest"] = _v(3.0, -2.0, -4.0)
    p["uchest"] = _v(3.0, -1.0, -2.0)
    p["neck"] = _v(-2.0, -3.0, -4.0)
    p["head"] = _v(-3.0, -6.0, -7.0)
    p["rsh"] = _v(0.0, 0.0, 4.0)
    p["lsh"] = _v(0.0, 0.0, 5.0)
    p["r_hand"] = ("hips", _v(-0.120, 0.105, 0.020), _v(0.25, -0.55, 0.80), _v(0.90, 0.30, -0.30), _v(-0.85, 0.0, -0.75))
    p["l_hand"] = ("head", _v(0.150, 0.035, 0.085), _v(0.10, 0.98, 0.05), _v(-0.05, -0.05, 1.0), _v(0.55, -1.0, 0.05))
    p["r_toe"] = _v(-0.085, 0.035)
    p["r_foot"] = _v(10.0, 0.0, 0.0)
    p["l_toe"] = _v(-0.035, 0.155)
    p["l_foot"] = _v(-12.0, 26.0, -16.0)
    p["l_shape"] = 1.0
    return p


def pose_walk_turn():
    """Caught mid-step toward the camera: weight on the back foot, arms out to the sides, head tilted."""
    p = stand()
    p["yaw"] = 6.0
    p["hips"] = _v(0.03, -0.014, 0.085)
    p["hips_rot"] = _v(-10.0, 2.0, -6.0)
    p["spine"] = _v(6.0, -2.0, 4.0)
    p["chest"] = _v(7.0, -2.0, 3.0)
    p["uchest"] = _v(6.0, -2.0, 1.0)
    p["neck"] = _v(-6.0, 0.0, 5.0)
    p["head"] = _v(-8.0, 2.0, 9.0)
    p["lsh"] = _v(0.0, 0.0, 5.0)
    p["rsh"] = _v(0.0, 0.0, -5.0)
    p["l_hand"] = ("upperChest", _v(0.385, -0.300, 0.055), _v(0.85, -0.45, 0.10), _v(0.20, -0.95, -0.10), _v(0.3, 0.2, -1.0))
    p["r_hand"] = ("upperChest", _v(-0.375, -0.330, -0.020), _v(-0.85, -0.45, 0.10), _v(-0.20, -0.95, -0.10), _v(-0.3, 0.2, -1.0))
    p["r_toe"] = _v(-0.005, 0.265)
    p["r_foot"] = _v(-8.0, 0.0, -10.0)
    p["l_toe"] = _v(0.075, 0.03)
    p["l_foot"] = _v(14.0, 30.0, 6.0)
    p["l_shape"] = 0.6
    p["r_shape"] = 0.6
    return p


def pose_nyan():
    """Cat paws beside the face."""
    p = stand()
    p["yaw"] = 0.0
    p["hips"] = _v(0.03, -0.03, 0.0)
    p["hips_rot"] = _v(0.0, 3.0, -6.0)
    p["spine"] = _v(0.0, 2.0, 4.0)
    p["chest"] = _v(0.0, 2.0, 3.0)
    p["uchest"] = _v(0.0, 0.0, 1.0)
    p["neck"] = _v(0.0, -2.0, 4.0)
    p["head"] = _v(0.0, -3.0, 8.0)
    p["lsh"] = _v(0.0, 0.0, 6.0)
    p["rsh"] = _v(0.0, 0.0, -6.0)
    p["l_hand"] = ("head", _v(0.112, 0.005, 0.105), _v(-0.05, -0.20, 0.97), _v(0.0, -0.97, -0.25), _v(0.45, -1.0, 0.15))
    p["r_hand"] = ("head", _v(-0.108, -0.045, 0.110), _v(0.05, -0.20, 0.97), _v(0.0, -0.97, -0.25), _v(-0.45, -1.0, 0.15))
    p["l_toe"] = _v(0.095, 0.045)
    p["l_foot"] = _v(10.0, 0.0, 0.0)
    p["r_toe"] = _v(-0.045, 0.075)
    p["r_foot"] = _v(-14.0, 28.0, -22.0)
    p["l_shape"] = 1.0
    p["r_shape"] = 1.0
    return p


def life_nyan(t, w, p):
    """Two "nyan nyan" beats: the paws bob in turn, the head and hips rock with them."""
    if w <= 0.0:
        return
    beat = 0.0
    for start in (0.35, 1.75):  # seconds after the pose is reached
        x = (t - start) / 1.0
        if 0.0 < x < 1.0:
            beat = math.sin(2 * math.pi * x * 2.0) * math.sin(math.pi * x)
    for key, sign in (("l_hand", 1.0), ("r_hand", -1.0)):
        if p[key][0] != "head":
            continue
        ref, off, fingers, palm, pull = p[key]
        b = beat * sign * w
        p[key] = (ref, off + _v(0.0, 0.030 * b, 0.022 * b), fingers + _v(0.0, -0.55 * b, 0.0), palm + _v(0.0, 0.0, -0.45 * b), pull)
    p["head"] = p["head"] + _v(0.0, 0.0, 5.0 * beat * w)
    p["hips"] = p["hips"] + _v(0.012 * beat * w, -0.006 * abs(beat) * w, 0.0)
    p["hips_rot"] = p["hips_rot"] + _v(0.0, 0.0, -2.5 * beat * w)


def life_peace(t, w, p):
    """A small wave of the peace hand right after the pose lands."""
    x = (t - 0.2) / 1.2
    if w <= 0.0 or not (0.0 < x < 1.0):
        return
    b = math.sin(2 * math.pi * x * 2.0) * math.sin(math.pi * x) * w
    if p["l_hand"][0] == "head":
        ref, off, fingers, palm, pull = p["l_hand"]
        p["l_hand"] = (ref, off + _v(0.010 * b, 0.0, 0.0), fingers + _v(0.22 * b, 0.0, 0.0), palm, pull)
    p["head"] = p["head"] + _v(0.0, 0.0, -2.0 * b)


def life_squat(t, w, p):
    """Rock a little on the toes while squatting, and tilt the head once."""
    if w <= 0.0:
        return
    s = math.sin(2 * math.pi * t / 2.6) * w
    p["hips"] = p["hips"] + _v(0.0, 0.010 * s, 0.006 * s)
    x = (t - 1.2) / 1.6
    if 0.0 < x < 1.0:
        p["head"] = p["head"] + _v(0.0, 0.0, 6.0 * math.sin(math.pi * x) * w)


# id, label, pose function, life function, hand shapes (left, right), build options
POSE_SPECS = [
    ("P001", "肩ごしに振り返る（手を腰に）", pose_look_back, None, ("relax", "relax"), {}),
    ("P002", "しゃがんで両手を頬に", pose_squat, life_squat, ("soft", "soft"), {"go": 30, "back": 28}),
    ("P003", "ピース（手を腰に）", pose_peace, life_peace, ("peace", "relax"), {}),
    ("P004", "歩きかけて振り向く", pose_walk_turn, None, ("soft", "soft"), {}),
    ("P005", "猫の手 にゃんにゃん", pose_nyan, life_nyan, ("paw", "paw"), {}),
]
POSE_CATEGORY = "09_ポーズ"


def _seg_dist(a0, a1, b0, b1):
    """Shortest distance between two segments (sampled; good to a few mm at these sizes)."""
    ta = np.linspace(0.0, 1.0, 17)[:, None]
    A = a0 + (a1 - a0) * ta
    B = b0 + (b1 - b0) * ta
    return float(np.min(np.linalg.norm(A[:, None, :] - B[None, :, :], axis=2)))


def torso_clearance(D, hips):
    """Gap in metres between the legs and the torso, taking both as capsules (negative = they overlap).
    Torso: spine -> upper chest (radius 10 cm) and the bust in front of the upper chest (radius 9 cm).
    Legs: thigh (radius 7.5 cm) and shin (radius 5.5 cm)."""
    P = cm.fk(D[None], hips[None], R)[0]
    uc = BI["upperChest"]
    bust = P[uc] + D[uc] @ _v(0.0, -0.03, 0.10)
    gap = 1e9
    for side in ("left", "right"):
        hip, knee, ankle = P[BI[side + "UpperLeg"]], P[BI[side + "LowerLeg"]], P[BI[side + "Foot"]]
        mid = hip + (knee - hip) * 0.45   # the top of the thigh always touches the belly: test from mid-thigh on
        gap = min(gap, _seg_dist(mid, knee, P[BI["chest"]], P[uc]) - 0.075 - 0.10)
        gap = min(gap, _seg_dist(mid, knee, bust, bust) - 0.075 - 0.09)
        gap = min(gap, _seg_dist(knee, ankle, P[BI["chest"]], P[uc]) - 0.055 - 0.10)
        gap = min(gap, _seg_dist(knee, ankle, bust, bust) - 0.055 - 0.09)
    return gap


def build_all():
    out = []
    for mid, label, fn, life, shapes, kw in POSE_SPECS:
        raw, opts = build_clip(fn(), life=life, shapes=shapes, **kw)
        gap = min(torso_clearance(raw["D"][f], raw["H"][f]) for f in range(raw["D"].shape[0]))
        print(f"[pose] {mid} {label}: legs to torso {gap * 100:+.1f} cm" + ("  <-- overlap" if gap < 0.0 else ""))
        out.append((mid, label, POSE_CATEGORY, raw, opts))
    return out
