"""Reference scoring, partial fixes and reading scope for the expression stages (Step 8)."""

import re
from pathlib import Path

import bridge_policies as _policies

PASS_SCORE = 95
# Only these two are scored, once per angle. Everything else is pass or fail.
SCORED = ("motion", "expression")
ANGLES = ("front", "L45", "R45", "L90", "R90", "high", "low")
MINIMUM_ITEMS = {
    "8-1A": ("eyes", "lids_lashes", "line_shade"),
    "8-1B": ("mouth", "teeth_tongue", "jaw_cheek", "line_shade"),
    "8-1C": ("eyes", "mouth", "line_shade"),
    "8-1": ("eyes", "mouth", "line_shade"),
    "8-2": ("eyes", "mouth", "cheek_nose_jaw", "line_shade"),
}
# Judged by eye_detail in the eye stages, so they need no separate acceptance there.
EYE_HEURISTICS = ("eyelash_inverted_normals", "highlight_behind_shadow")

# Sections to read before starting. Titles are prefixes of the Japanese "## " headings.
# Files not listed for a stage are short enough to read whole.
SECTIONS = {
    "8-1A": {
        "eye-modeling.md": ("画角補正前に", "閉眼の接触", "目の画角変形", "目と顎の必須検収", "睫毛の仕上げ",
                            "1. ", "4. ", "12. ", "繰り返した失敗"),
        "expression-adjustment.md": ("表情の工程を分けて", "表情の時間割", "表情動画のカメラ", "睫毛を表情追加",
                                     "目の閉じ方", "目頭の白い線", "確認する順序"),
    },
    "8-1B": {
        "mouth-shapes.md": ("8-1B と 8-1C", "リップの検品", "唇の断面", "開口の基準", "手順", "具体的な調整",
                            "表情ごとの歯列配置", "組み合わせ"),
        "expression-adjustment.md": ("表情の工程を分けて", "口の横顔", "影・描かれた線", "確認する順序"),
        "eye-modeling.md": ("目と顎の必須検収",),
    },
    "8-1C": {
        "eye-modeling.md": ("画角補正前に", "閉眼の接触", "目の画角変形", "目と顎の必須検収", "8. ", "9. ", "12. "),
        "mouth-shapes.md": ("8-1B と 8-1C", "唇の断面", "開口の基準", "表情ごとの歯列配置", "組み合わせ"),
        "expression-adjustment.md": ("表情の工程を分けて", "表情の時間割", "表情動画のカメラ", "悲しげな目",
                                     "影・描かれた線", "確認する順序", "8-1C 参考動画"),
    },
    "8-2": {
        "eye-modeling.md": ("閉眼の接触", "目と顎の必須検収", "視線移動の途中", "5. ", "6. "),
        "mouth-shapes.md": ("唇の断面", "開口の基準", "組み合わせ", "応用："),
        "expression-adjustment.md": ("Step 8-2", "表情レベルの選び方", "パーフェクトシンク", "確認する順序", "応用："),
    },
}
for _rows in SECTIONS.values():
    _rows["model-tools.md"] = ("含まれるもの", "AIが行う順序", "レポートで分かる範囲")
# The English mouth guide has no counterpart for this Japanese section (zero-based index).
_EN_MISSING = {"mouth-shapes.md": 2}


def review_only(plan):
    return _policies.resolve_mouth_mode(plan) in ("neutral", "preserve")


def is_fix(step, plan):
    """A partial fix edits only the requested area and never closes a stage."""
    return (step == 8 and isinstance(plan, dict) and plan.get("faceScope") == "fix"
            and not review_only(plan))


def scored(step, plan, kind=""):
    """Stages that repeat until motion and expression pass."""
    return step == 8 and kind != "cleanup" and isinstance(plan, dict) and not review_only(plan)


def completion_rule(step, plan):
    if not scored(step, plan):
        return ""
    if is_fix(step, plan):
        items = "motion・expression のうち直した所に関わる方"
        rest = ""
    else:
        items = "motion（動き）と expression（表情）の2つ"
        rest = ("minimum に %s の所見を1行ずつ（採点用の動画で見える破綻がないこと）。"
                "監査の指摘が残る場合は minimum.accepted に finding（エラー文に出る識別名）、reason（見えない理由）、"
                "compare（確かめたラベル）。監査の終了コードと未加工JSONはそのまま提出する。"
                % "・".join(MINIMUM_ITEMS.get(plan.get("step8_sub"), MINIMUM_ITEMS["8-1C"])))
    return (
        "完了条件｜face_review.reference_review に、fixer（修正担当）、reviewer（評価したサブエージェント。fixer と別）、"
        "references（照合した原画・動画のパス）、files（ラベルごとの小文字SHA256）、items を記録。"
        "items は%s。それぞれ angles（%s の点。すべて%d以上）、before（前の版の最低点。初回は null）、reason（点の根拠）、"
        "compare（リファレンスと保存版を並べた画像か動画のラベル。先頭は [compare]。全角度を1本の動画か1枚にまとめてよい）。%s"
        "前の版がある場合は kept に review（変更しない部位を前の版と比べた所見）と compare（先頭が [kept] のラベル）。"
        "点数不足、比較画像の欠落・差し替えは完了にならない。" % (items, "・".join(ANGLES), PASS_SCORE, rest)
    )


def fix_policy():
    return ("部分修正。指定された所だけを直し、ほかの形・キー・骨・材質は変えない。元の保存版を残して別名で保存する。"
            "工程全体の監査と動画の再提出は不要。[face-source] の .blend を登録し、face_review に tool、status、finding_count、"
            "model_sha256、reference_review を記録。before と kept は必須。工程のチェックは更新されない。"
            "8-2 へ進む前に 8-1C で全体を検査する。")


# Policies that describe a whole stage. A partial fix does not need them.
_STAGE_KEYS = ("active_audit_gates", "quality_audit_gates", "face_review_policy", "facial_staged_policy",
               "mouth_performance_policy", "mouth_rig_resolved", "arkit_policy", "expression_sheet_policy",
               "expression_video_policy", "expression_video_params", "checklist_rule")


def apply_policies(req, plan, out):
    step = int(req.get("step") or 1)
    if req.get("type") == "cleanup":
        return out
    if is_fix(step, plan):
        for key in _STAGE_KEYS:
            out.pop(key, None)
        out["face_fix_policy"] = fix_policy()
    rule = completion_rule(step, plan)
    if rule:
        out["reference_review_policy"] = rule
    return out


def open_findings(doc):
    """Names of the unresolved items in one audit report."""
    rows = []
    for item in doc.get("findings") or (doc.get("mechanical") or {}).get("findings") or []:
        if isinstance(item, dict):
            where = item.get("object") or item.get("part") or item.get("name") or item.get("bone") or ""
            rows.append(("%s %s" % (item.get("code") or item.get("kind") or "?", where)).strip())
        else:
            rows.append(str(item))
    for source in (doc, doc.get("mechanical") or {}):
        for item in source.get("warnings") or []:
            rows.append(str(item.get("code") or item.get("message") or item) if isinstance(item, dict) else str(item))
    return list(dict.fromkeys(rows))


def has_itemised_findings(doc):
    """True when a finished audit lists every finding it counts."""
    if str(doc.get("status") or "").strip().lower() not in ("", "ok", "findings", "completed_with_findings", "warnings"):
        return False
    mech = doc.get("mechanical") or {}
    rows = doc.get("findings") or mech.get("findings") or []
    counts = [c for c in (doc.get("finding_count"), mech.get("finding_count")) if type(c) is int]
    return bool(open_findings(doc)) and all(c == len(rows) for c in counts)


def accepted(doc):
    """Findings that the reviewer confirmed to be invisible in the scored footage."""
    review = doc.get("reference_review")
    minimum = review.get("minimum") if isinstance(review, dict) else None
    rows = minimum.get("accepted") if isinstance(minimum, dict) else None
    return {r["finding"]: r for r in rows if isinstance(r, dict) and isinstance(r.get("finding"), str)} \
        if isinstance(rows, list) else {}


def check_reference_review(req, plan, doc, folder, root, checksum, docs=()):
    """Reject a completion unless motion and expression pass from every angle."""
    import math

    def need(ok, reason):
        if not ok:
            raise ValueError("reference-review: " + reason)

    def text(v):
        return isinstance(v, str) and bool(v.strip())

    def score(v):
        return type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 100

    review = doc.get("reference_review")
    need(isinstance(review, dict), "リファレンスとの採点記録が必要です")
    need(text(review.get("fixer")) and text(review.get("reviewer"))
         and review["fixer"].strip().lower() != review["reviewer"].strip().lower(),
         "修正担当とは別のサブエージェントが評価してください")
    refs = review.get("references")
    need(isinstance(refs, list) and refs and all(text(r) for r in refs), "照合したリファレンスのパスが必要です")
    for r in refs:
        path = Path(r)
        need((path if path.is_absolute() else Path(root) / path).is_file(), "リファレンスがありません " + r)

    files = review.get("files")
    need(isinstance(files, dict), "比較画像のSHA256が必要です")

    def evidence(labels, prefix):
        need(isinstance(labels, list) and labels and all(text(x) and x.startswith(prefix) for x in labels),
             prefix + " の比較画像か動画が必要です")
        for label in labels:
            rows = [r for r in req.get("results", []) if r.get("label") == label and r.get("kind") in ("image", "video")]
            name = rows[-1].get("name") if rows else None
            need(text(name) and Path(name).name == name, label + " を登録してください")
            path = Path(folder) / name
            need(path.is_file() and not path.is_symlink() and checksum(path) == files.get(label), label + " の差し替え・欠落")

    items = review.get("items")
    need(isinstance(items, dict) and items, "動きと表情の採点が必要です")
    need(set(items) <= set(SCORED), "採点するのは motion と expression だけです")
    fix = is_fix(req.get("step"), plan)
    if not fix:
        missing = [k for k in SCORED if k not in items]
        need(not missing, "未採点の項目 " + ", ".join(missing))
    previous = False
    for key, row in items.items():
        need(isinstance(row, dict) and text(row.get("reason")), key + " の根拠が必要です")
        angles = row.get("angles")
        need(isinstance(angles, dict) and all(score(angles.get(a)) for a in ANGLES),
             "%s は %s の点数が必要です" % (key, "・".join(ANGLES)))
        low = [a for a in ANGLES if angles[a] < PASS_SCORE]
        need(not low, "%s の %s が %d%% 未満です" % (key, "・".join("%s %g%%" % (a, angles[a]) for a in low), PASS_SCORE))
        need("before" in row and (row["before"] is None or score(row["before"])), key + " の前の版の点が必要です。初回は null")
        previous = previous or row["before"] is not None
        need(not fix or row["before"] is not None, key + " は修正前の点も必要です")
        evidence(row.get("compare"), "[compare]")
    if not fix:
        minimum = review.get("minimum")
        names = MINIMUM_ITEMS.get((plan or {}).get("step8_sub"), MINIMUM_ITEMS["8-1C"])
        need(isinstance(minimum, dict) and all(text(minimum.get(k)) for k in names),
             "最低水準の所見が必要です " + "・".join(names))
        need(isinstance(minimum.get("accepted", []), list), "accepted は配列で指定してください")
        passed = accepted(doc)
        for name, row in passed.items():
            need(text(row.get("reason")), "見えない理由が必要です " + name)
            evidence(row.get("compare"), "[")
        eye_stage = (plan or {}).get("step8_sub") in ("8-1A", "8-1C")
        for report in docs:
            for name in open_findings(report):
                if eye_stage and report.get("command") == "eye-audit" and name.split(" ")[0] in EYE_HEURISTICS:
                    continue
                need(name in passed, "見える破綻なら直し、見えないなら minimum.accepted に記録してください: " + name)
    if previous:
        kept = review.get("kept")
        need(isinstance(kept, dict) and text(kept.get("review")), "変更しない部位を前の版と比べてください")
        evidence(kept.get("compare"), "[kept]")


_SENTENCE = re.compile(r"[^。\n]*(?:。|\n|$)")


def trim_repeated(policies, text):
    """Drop policy sentences already present in the request text or an earlier policy."""
    seen = [text or ""]

    def trim(value):
        kept, dropped = [], False
        for part in _SENTENCE.findall(value):
            core = part.strip()
            # A short sentence depends on the one before it, so it only goes along with that one.
            if core and (len(core) >= 15 or dropped) and any(core in s for s in seen):
                dropped = True
                continue
            dropped = False
            kept.append(part)
        seen.append(value)
        return "".join(kept).strip()

    out = {}
    for key, value in policies.items():
        if key == "active_audit_gates":
            rows = []
            for gate in value:
                rule = trim(gate["rule"])
                rows.append(dict(gate, rule=rule or "依頼文に記載。"))
            out[key] = rows
        elif key == "quality_audit_gates" and policies.get("active_audit_gates"):
            continue  # The same rules, joined into one string.
        elif isinstance(value, str):
            short = trim(value)
            out[key] = short or "依頼文に記載。"
        else:
            out[key] = value
    return out


def _headings(body):
    """Level-two headings outside code fences, as (line number, title)."""
    rows, fenced = [], False
    for number, line in enumerate(body.splitlines(), 1):
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and line.startswith("## "):
            rows.append((number, line[3:].strip()))
    return rows


def read_sections(paths, step, sub):
    """Line ranges to read first in the long references. Unlisted files are read whole."""
    if step != 8 or sub not in SECTIONS:
        return []
    out = []
    for raw in paths:
        path = Path(raw)
        wanted = SECTIONS[sub].get(path.name)
        if not wanted:
            continue
        english = path.parent.name == "en"
        source = path.parent.parent / path.name if english else path
        titles = [t for _, t in _headings(source.read_text(encoding="utf-8"))]
        body = path.read_text(encoding="utf-8")
        rows = _headings(body)
        total = len(body.splitlines())
        ends = [n - 1 for n, _ in rows[1:]] + [total]
        sections = []
        for index, title in enumerate(titles):
            if not title.startswith(wanted):
                continue
            if english and path.name in _EN_MISSING:
                gap = _EN_MISSING[path.name]
                if index == gap:
                    continue
                index -= index > gap
            sections.append({"title": rows[index][1], "lines": "%d-%d" % (rows[index][0], ends[index])})
        out.append({"path": str(path), "sections": sections})
    return out


def guide_for_step(body, step, sub=""):
    """Common rules plus the chosen step. The face sections are shared by 4-2 and Step 8."""
    keep, tag, fenced = [], None, False
    face = step == 8 or (step == 4 and sub in ("", "4-2"))
    for line in body.splitlines(keepends=True):
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and re.match(r"#{2,3} ", line):
            number = re.match(r"### Step (\d+)", line)
            if number:
                tag = int(number.group(1))
            elif line.startswith("## 4-2・8-1・8-2"):
                tag = "face"
            elif line.startswith("## 3. "):
                tag = None
        if tag is None or tag == step or (tag == "face" and face):
            keep.append(line)
    return "".join(keep)
