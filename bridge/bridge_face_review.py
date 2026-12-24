"""Reference scoring, partial fixes and reading scope for the expression stages (Step 8)."""

import re
from pathlib import Path

import bridge_policies as _policies

PASS_SCORE = 95
_COMMON = ("line_shade", "motion", "angles")
REVIEW_ITEMS = {
    "8-1A": ("eyes", "lids_lashes") + _COMMON,
    "8-1B": ("mouth", "teeth_tongue", "jaw_cheek") + _COMMON,
    "8-1C": ("eyes", "mouth", "expression") + _COMMON,
    "8-1": ("eyes", "mouth", "expression") + _COMMON,
    "8-2": ("eyes", "mouth", "cheek_nose_jaw") + _COMMON,
}
_ALL_ITEMS = tuple(dict.fromkeys(i for row in REVIEW_ITEMS.values() for i in row))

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


def completion_rule(step, plan):
    if step != 8 or not isinstance(plan, dict) or review_only(plan):
        return ""
    if is_fix(step, plan):
        items = "直した部位だけ（%s から選ぶ）" % "・".join(_ALL_ITEMS)
    else:
        items = "%s の全項目" % "・".join(REVIEW_ITEMS.get(plan.get("step8_sub"), REVIEW_ITEMS["8-1C"]))
    return (
        "完了条件｜face_review.reference_review に、fixer（修正担当）、reviewer（評価したサブエージェント。fixer と別）、"
        "references（照合した原画・動画のパス）、files（ラベルごとの小文字SHA256）、items を記録。"
        "items は%s。それぞれ score（%d以上）、before（前の版の点。初回は null）、reason（点の根拠）、"
        "compare（リファレンスと保存版を同じ画角・表情で並べた画像か動画のラベル。先頭は [compare]）。"
        "前の版がある場合は kept に review（変更しない部位を前の版と比べた所見）と compare（先頭が [kept] のラベル）。"
        "点数不足、前の版からの低下、比較画像の欠落・差し替えは完了にならない。" % (items, PASS_SCORE)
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


def check_reference_review(req, plan, doc, folder, root, checksum):
    """Reject a completion without independent, evidenced scores against the reference."""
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
    need(isinstance(items, dict) and items, "項目ごとの採点が必要です")
    need(set(items) <= set(_ALL_ITEMS), "未定義の採点項目 " + ", ".join(sorted(set(items) - set(_ALL_ITEMS))))
    fix = is_fix(req.get("step"), plan)
    if not fix:
        expected = REVIEW_ITEMS.get((plan or {}).get("step8_sub"), REVIEW_ITEMS["8-1C"])
        missing = [k for k in expected if k not in items]
        need(not missing, "未採点の項目 " + ", ".join(missing))
    previous = False
    for key, row in items.items():
        need(isinstance(row, dict) and score(row.get("score")) and text(row.get("reason")), key + " の点数と根拠が必要です")
        need(row["score"] >= PASS_SCORE, "%s が %g%% です。%d%%以上まで修正してください" % (key, row["score"], PASS_SCORE))
        need("before" in row and (row["before"] is None or score(row["before"])), key + " の前の版の点が必要です。初回は null")
        if row["before"] is not None:
            previous = True
            need(row["score"] >= row["before"], key + " が前の版より下がっています。変更を戻してください")
        else:
            need(not fix, key + " は修正前の点も必要です")
        evidence(row.get("compare"), "[compare]")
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
