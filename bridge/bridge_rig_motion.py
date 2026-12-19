"""Verify Step 5 motion reports against the corresponding static rig audit."""
import hashlib
import math
from pathlib import Path
import re


SCHEMA = "lida.rig-motion.v1"
SIDES = ("left", "right")
BONES = {side + part for side in SIDES
         for part in ("UpperLeg", "LowerLeg", "Foot", "UpperArm", "LowerArm", "Hand")}
CASES = {"spread"} | {side + "_" + action for side in SIDES
                      for action in ("leg", "arm", "ankle", "wrist")}


def require(condition, message):
    if not condition:
        raise ValueError("Step 5 rig-motion: " + message)


def valid(value, upper):
    return type(value) in (int, float) and 0 <= value <= upper and math.isfinite(value)


def verify(entries, documents):
    by_command = {}
    for entry, doc in zip(entries, documents):
        command = doc.get("command")
        if command in ("rig-audit", "rig-motion", "rig-motion-review"):
            require(command not in by_command, "duplicate " + command)
            by_command[command] = doc, entry["report_path"]
    require(set(by_command) == {"rig-audit", "rig-motion", "rig-motion-review"},
            "rig-audit、rig-motion、rig-motion-review の3件が必要です")
    static = by_command["rig-audit"][0]
    motion, path = by_command["rig-motion"]
    review = by_command["rig-motion-review"][0]
    try:
        digest = motion["input"]["sha256"]
        require(isinstance(digest, str) and re.fullmatch("[0-9a-f]{64}", digest)
                and static["input"]["sha256"] == digest == review["model_sha256"]
                and static["input"]["unchanged_after_command"] is True
                and motion["input"]["unchanged_after_command"] is True
                and static["rig"] == motion["rig"] and motion["rig"]
                and static["humanoid_mapping"]["source"]["sha256"] == motion["map_sha256"]
                and re.fullmatch("[0-9a-f]{64}", motion["map_sha256"])
                and motion["objects"] and set(motion["objects"]) == set(static["meshes"]),
                "静止検査と動作検査のモデル・リグ・対応表・対象メッシュを合わせてください")
        require(static["status"] == "inspected" and static["mechanical"]["finding_count"] == 0
                and not static["mechanical"]["findings"], "rig-audit")
        require(motion["schema"] == SCHEMA and motion["status"] == "inspected"
                and not motion["findings"] and motion["finding_count"] == 0,
                "動作検査で未解決の指摘があります")
        require(review["status"] == "ok" and review["motion_sha256"] == hashlib.sha256(Path(path).read_bytes()).hexdigest()
                and not review.get("findings") and review.get("finding_count", 0) == 0,
                "動作レポートと目視記録の対応を確認してください")
        n = motion["steps"]
        require(type(n) is int and 4 <= n <= 30 and set(motion["cases"]) == CASES,
                "開脚と左右各4動作の往復が必要です")
        require(set(motion["bones"]) == BONES and len(set(motion["bones"].values())) == len(BONES)
                and all(type(motion["probe_count"][k]) is int and motion["probe_count"][k] >= 3
                        and valid(motion["limits_mm"][k], 1e6) for k in BONES), "bone probes")
        for case, rows in motion["cases"].items():
            require(len(rows) == 4*n+1, case + " sample count")
            for i, row in enumerate(rows):
                t = (i % (2*n)) / n
                require(row["phase"] == int(i >= 2*n) and row["amount"] == min(t, 2-t)
                        and isinstance(row["edges"], dict)
                        and (row["amount"] or valid(row["return_mm"], .1)), case + " return")
                for k in BONES:
                    err, jump = row["rotations"][k]
                    track = row["tracking"][k]
                    limit = motion["limits_mm"][k]
                    require(valid(err, 10) and valid(jump, 60) and valid(row["turns_deg"][k], 180)
                            and valid(track["median_mm"], limit) and valid(track["peak_mm"], 2 * limit)
                            and track["peak_mm"] >= track["median_mm"]
                            and track["vertex"][0] in motion["objects"]
                            and (row["amount"] or row["turns_deg"][k] <= 1), case + "/" + k)
            if case == "spread":
                require(all(rows[n]["turns_deg"][side+"UpperLeg"] >= 50 and
                            rows[3*n]["turns_deg"][side+"LowerLeg"] >= 30 for side in SIDES), case)
            else:
                side, action = case.split("_")
                part, minimum = {"leg": ("UpperLeg", 50), "arm": ("UpperArm", 35),
                                 "ankle": ("Foot", 15), "wrist": ("Hand", 45)}[action]
                require(all(rows[i]["turns_deg"][side+part] >= minimum for i in (n, 3*n)), case)
            note = review["case_notes"][case]
            require(isinstance(note, str) and note.strip(), case + " 目視記録がありません")
        require(isinstance(review["playback"], str) and review["playback"].strip(),
                "連続動作の確認箇所を記録してください")
    except (KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
        raise ValueError("Step 5 rig-motion: レポート形式または検査項目が不足しています " + str(exc)) from exc
