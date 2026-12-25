"""Scoring gate, partial fixes, reading scope and repeated-instruction trimming."""
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))
sys.path.insert(0, str(ROOT / "tests"))
import bridge_face_review as face  # noqa: E402
import bridge_policies as policies  # noqa: E402
import chara_bridge  # noqa: E402
from test_bridge import _IsolatedDataMixin, reference_review_fixture  # noqa: E402

REFS = ROOT / "skills" / "lida-avatar-workflow" / "references"
FULL = "標準表情（基本母音・瞬き・感情）"


class TestReferenceReview(_IsolatedDataMixin, unittest.TestCase):
    def setUp(self):
        self._isolate_data()

    def request(self, **plan):
        return chara_bridge.create_request({"step": 8, "title": "t", "plan": plan})

    def check(self, req, plan, review, docs=()):
        req = chara_bridge.load_req(req["id"])
        folder = chara_bridge.req_dir(req["id"]) / "results"
        face.check_reference_review(req, plan, {"reference_review": review}, folder, chara_bridge.workspace_root(),
                                    lambda p: hashlib.sha256(p.read_bytes()).hexdigest(), docs)

    def test_scores_and_evidence(self):
        for sub, names in face.MINIMUM_ITEMS.items():
            plan = {"step8_sub": sub}
            req = self.request(**plan)
            good = reference_review_fixture(chara_bridge.load_req(req["id"]), sub, before=99)
            self.check(req, plan, good)  # A small drop is fine while every angle stays at 95 or above.
            first = copy.deepcopy(good)
            for row in first["items"].values():
                row["before"] = None
            del first["kept"]
            self.check(req, plan, first)

            def reject(pattern, change):
                bad = copy.deepcopy(good)
                change(bad)
                with self.assertRaisesRegex(ValueError, pattern):
                    self.check(req, plan, bad)
            for key in face.SCORED:
                for angle in face.ANGLES:
                    reject(angle + " 94.9%", lambda r: r["items"][key]["angles"].update({angle: 94.9}))
                    reject("点数が必要", lambda r: r["items"][key]["angles"].pop(angle))
                reject("点数が必要", lambda r: r["items"][key]["angles"].update(front=True))
                reject("点数が必要", lambda r: r["items"][key]["angles"].update(front=float("nan")))
                reject("根拠", lambda r: r["items"][key].update(reason=" "))
                reject("前の版の点", lambda r: r["items"][key].pop("before"))
                reject("未採点", lambda r: r["items"].pop(key))
                reject("compare", lambda r: r["items"][key].update(compare=["[kept] face"]))
                reject("登録して", lambda r: r["items"][key].update(compare=["[compare] unknown"]))
            reject("だけです", lambda r: r["items"].update(line_shade=r["items"]["motion"]))
            reject("最低水準", lambda r: r["minimum"].pop(names[0]))
            reject("最低水準", lambda r: r.pop("minimum"))
            reject("別のサブエージェント", lambda r: r.update(reviewer=" Main "))
            reject("リファレンスがありません", lambda r: r.update(references=["missing.png"]))
            reject("パスが必要", lambda r: r.update(references=[]))
            reject("差し替え", lambda r: r["files"].update({"[compare] sheet": "0" * 64}))
            reject("変更しない部位", lambda r: r.pop("kept"))
            with self.assertRaisesRegex(ValueError, "採点記録"):
                self.check(req, plan, None)

    def test_invisible_findings_need_a_recorded_reason(self):
        plan = {"step8_sub": "8-1B"}
        req = self.request(**plan)
        review = reference_review_fixture(chara_bridge.load_req(req["id"]), "8-1B")
        sweep = dict(command="sweep", status="completed_with_findings", summary=dict(with_problems=1),
                     warnings=["aa: 2 surface ripples (>25 deg change) at 0.50"])
        name = sweep["warnings"][0]
        self.assertEqual(face.open_findings(sweep), [name])
        with self.assertRaisesRegex(ValueError, "surface ripples"):
            self.check(req, plan, review, [sweep])
        row = dict(finding=name, reason="inside the cavity", compare=["[compare] sheet"])
        review["minimum"]["accepted"] = [row]
        self.check(req, plan, review, [sweep])
        for change, pattern in ((dict(reason=""), "見えない理由"), (dict(compare=[]), "比較画像"), (dict(finding="aa"), "ripples")):
            bad = copy.deepcopy(review)
            bad["minimum"]["accepted"] = [dict(row, **change)]
            with self.assertRaisesRegex(ValueError, pattern):
                self.check(req, plan, bad, [sweep])

        def submit(doc, code=2, minimum=True):
            path = chara_bridge.req_dir(req["id"]) / "sweep.json"
            path.write_text(json.dumps(doc), encoding="utf-8")
            return chara_bridge._validate_audit_evidence(
                [dict(tool="shape_key_sweep", exit_code=code, report_path=str(path))], minimum=minimum)
        self.assertEqual(submit(sweep)[1], [sweep])
        counted = dict(status="findings", findings=[dict(code="x")], mechanical=dict(finding_count=2))
        for args in ((sweep, 2, False), (sweep, 1), (dict(sweep, status="error"),), (dict(status="ok"),), (counted,)):
            with self.assertRaises(ValueError):
                submit(*args)

    def test_full_stage_completes_with_an_accepted_finding(self):
        plan = dict(step8_sub="8-1B", expression=FULL)
        done = chara_bridge.load_req(self.request(step8_sub="8-1A")["id"])
        done.update(status="done", face_stage="8-1A", face_finished=1, eye_base_verified=True,
                    eye_orbit_verified=True, eye_detail_verified=True)
        chara_bridge.save_req(done)
        req = self.request(**plan)
        evidence = self.face_fixture(req)
        path = Path(evidence[0]["report_path"])
        doc = json.loads(path.read_text())
        name = "aa: 1 faces collapse at 0.50"
        sweep = path.with_name("sweep.json")
        sweep.write_text(json.dumps(dict(command="sweep", tool="shape_key_sweep", status="completed_with_findings",
                                         warnings=[name], summary=dict(with_problems=1))))
        body = {"id": req["id"], "audit_evidence": [evidence[0], dict(tool="shape_key_sweep", exit_code=2, report_path=str(sweep))]}
        with self.assertRaisesRegex(ValueError, "collapse"):
            chara_bridge.t_complete(body)
        doc["reference_review"]["minimum"]["accepted"] = [dict(finding=name, reason="hidden", compare=["[compare] sheet"])]
        path.write_text(json.dumps(doc))
        out = chara_bridge.t_complete(body)
        self.assertEqual(out["accepted_findings"], [name])
        saved = chara_bridge.load_req(req["id"])
        self.assertEqual((saved["status"], saved["face_stage"], saved["accepted_findings"]), ("done", "8-1B", [name]))

    def finish_fix(self, sub="8-1A", **change):
        plan = dict(step8_sub=sub, faceScope="fix", expression=FULL)
        req = chara_bridge.load_req(self.request(**plan)["id"])
        src = chara_bridge.req_dir(req["id"]) / "fix.blend"
        src.write_bytes(b"fixed")
        chara_bridge.t_result({"id": req["id"], "path": str(src), "label": "[face-source]"})
        review = reference_review_fixture(chara_bridge.load_req(req["id"]), sub, before=90)
        review["items"] = {"expression": review["items"]["expression"]}
        del review["minimum"]
        review.update(change)
        doc = dict(tool="face_review", status="ok", finding_count=0,
                   model_sha256=hashlib.sha256(b"fixed").hexdigest(), reference_review=review)
        path = src.with_name("fix.json")
        path.write_text(json.dumps(doc), encoding="utf-8")
        out = chara_bridge.t_complete({"id": req["id"], "check_all": True, "checked_indices": [0, 1], "audit_evidence": [
            {"tool": "face_review", "exit_code": 0, "report_path": str(path)}]})
        return out, chara_bridge.load_req(req["id"])

    def test_partial_fix_completes_without_closing_a_stage(self):
        out, req = self.finish_fix()
        self.assertEqual((req["status"], req["face_fix"]), ("done", "8-1A"))
        self.assertNotIn("face_stage", req)
        self.assertNotIn("project_updated", out)
        with self.assertRaisesRegex(ValueError, "変更しない部位"):
            self.finish_fix(kept=None)
        # A fix cannot replace a stage review.
        with self.assertRaisesRegex(ValueError, "8-1A"):
            chara_bridge._face_sequence({"step": 8, "id": "x"}, {"step8_sub": "8-1B"}, [{"tool": "face_review"}])
        # Keep-shape requests stay inspections even if the flag is present.
        self.assertFalse(face.is_fix(8, dict(faceScope="fix", expressionStyle="preserve")))
        self.assertFalse(face.is_fix(4, dict(faceScope="fix")))

    def test_extension_needs_a_full_review_after_a_fix(self):
        def done(**extra):
            req = chara_bridge.load_req(self.request(step8_sub="8-1C")["id"])
            req.update(status="done", **extra)
            chara_bridge.save_req(req)
        done(face_stage="8-1C", face_finished=10)
        target = dict(step=8, id="x")
        doc = [dict(tool="face_review", model_sha256="a")]
        chara_bridge._face_sequence(dict(target), {"step8_sub": "8-2"}, doc)
        done(face_fix="8-1A", face_finished=20)
        with self.assertRaisesRegex(ValueError, "8-1C"):
            chara_bridge._face_sequence(dict(target), {"step8_sub": "8-2"}, doc)
        done(face_stage="8-1C", face_finished=30)
        chara_bridge._face_sequence(dict(target), {"step8_sub": "8-2"}, doc)

    def test_fix_request_is_short(self):
        def sent(**extra):
            return chara_bridge.for_agent(self.request(step8_sub="8-1A", expression=FULL, **extra))
        fix, full = sent(faceScope="fix"), sent()
        self.assertIn("face_fix_policy", fix)
        for key in ("active_audit_gates", "facial_staged_policy", "face_review_policy"):
            self.assertNotIn(key, fix)
            self.assertIn(key, full)
        for row in (fix, full):
            self.assertIn("reference_review", row["reference_review_policy"])
        self.assertNotIn("reference_review_policy", sent(expressionStyle="preserve"))

    def test_socket_result_is_reused_only_for_the_same_eye_shape(self):
        req = chara_bridge.load_req(self.request(step8_sub="8-1A")["id"])
        req.update(status="done", face_stage="8-1A", face_finished=1, eye_base_verified=True, eye_shape="a" * 64)
        chara_bridge.save_req(req)
        audit = lambda sha: [dict(command="eye-audit", eye_shape=dict(sha256=sha))]
        check = chara_bridge._check_eye_base_reuse
        check({"reuse": req["id"]}, audit("a" * 64))
        for base, docs in (({"reuse": "old"}, audit("a" * 64)), ({"reuse": req["id"]}, audit("b" * 64)),
                           ({"reuse": req["id"]}, [dict(command="eye-audit", eye_shape=None)]),
                           ({"reuse": req["id"]}, [])):
            with self.assertRaisesRegex(ValueError, "eye-base"):
                check(base, docs)

    def test_repeated_sentences_are_sent_once(self):
        rule = "同じカメラと照明で正面と左右の斜めを比較する。"
        other = "保存版を開き直してから結果を記録すること。"
        out = face.trim_repeated({"a": rule + other, "b": other + "短い。", "n": 3,
                                  "active_audit_gates": [dict(id="x", title="x", rule=rule)],
                                  "quality_audit_gates": rule}, "依頼。\n" + rule)
        self.assertEqual(out, {"a": other, "b": "短い。", "n": 3,
                               "active_audit_gates": [dict(id="x", title="x", rule="依頼文に記載。")]})

    def test_nothing_is_lost_when_trimming(self):
        for sub in ("8-1A", "8-1B", "8-1C", "8-2"):
            plan = dict(step8_sub=sub, expression=FULL)
            raw = policies.build_agent_policies({"step": 8}, plan)
            text = raw["active_audit_gates"][0]["rule"]
            joined = text + json.dumps(face.trim_repeated(raw, text), ensure_ascii=False)
            whole = "。".join([v for k, v in raw.items() if isinstance(v, str) and k != "quality_audit_gates"]
                             + [g["rule"] for g in raw["active_audit_gates"]])
            for sentence in whole.replace("\n", "。").split("。"):
                self.assertIn(json.dumps(sentence.strip(), ensure_ascii=False)[1:-1], joined)

    def test_sections_exist_in_both_languages(self):
        for sub, rows in face.SECTIONS.items():
            for name, prefixes in rows.items():
                titles = [t for _, t in face._headings((REFS / name).read_text(encoding="utf-8"))]
                for prefix in prefixes:
                    self.assertTrue(any(t.startswith(prefix) for t in titles), (sub, name, prefix))
                english = [t for _, t in face._headings((REFS / "en" / name).read_text(encoding="utf-8"))]
                self.assertEqual(len(titles) - (name in face._EN_MISSING), len(english), name)
            for folder in (REFS, REFS / "en"):
                for row in face.read_sections([str(folder / n) for n in rows], 8, sub):
                    lines = Path(row["path"]).read_text(encoding="utf-8").splitlines()
                    for s in row["sections"]:
                        start, end = map(int, s["lines"].split("-"))
                        self.assertEqual(lines[start - 1], "## " + s["title"])
                        self.assertTrue(end == len(lines) or lines[end].startswith("## "))
        jaw = face.read_sections([str(REFS / "en" / "mouth-shapes.md")], 8, "8-1B")[0]["sections"]
        self.assertIn("Drive opening with a jaw bone", [s["title"] for s in jaw])
        self.assertEqual(face.read_sections([str(REFS / "eye-modeling.md")], 4, "4-2"), [])

    def test_guide_by_step(self):
        full = chara_bridge.t_guide({})
        short = chara_bridge.t_guide({"step": 8, "sub": "8-1A"})
        self.assertLess(len(short), len(full) * .65)
        for text in ("## 1. 必ず守る共通ルール", "### Step 8:", "## 表情の工程を分けて検収する", "## 3. 完了報告の書き方",
                     policies.EXPRESSION_REVIEW_PROMPT):
            self.assertIn(text, short)
        self.assertNotIn("### Step 4:", short)
        self.assertNotIn("## 表情の工程を分けて", chara_bridge.t_guide({"step": 7}))
        self.assertIn("## 表情の工程を分けて", chara_bridge.t_guide({"step": 4, "sub": "4-2"}))
        for bad in ("x", 0, 11, None):
            self.assertEqual(chara_bridge.t_guide({"step": bad}), full)


if __name__ == "__main__":
    unittest.main()
