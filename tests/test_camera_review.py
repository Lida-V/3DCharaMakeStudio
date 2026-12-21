import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "bridge"), str(ROOT / "skills/lida-avatar-workflow/scripts")]
import chara_bridge as bridge
import lida_camera_review as camera


def plan(mode):
    return dict(step8_sub="8-1B" if mode == "baseline" else "8-1C",
                cameraReview=dict(version=1, mode=mode))


class Review(unittest.TestCase):
    def setUp(self):
        self.report = dict(model_sha256="abc", review="matched", mode="compare", applied=False,
                           base_checked=True, decision="base", matched=True, reopened=True,
                           eyes="lids", cheeks="balanced", nose="stable", mouth="clear",
                           jaw="smooth", transitions="no pops",
                           samples=[[0,.2,.5,0,0,0],[1,0,0,0,0,0],[2,.3,.5,0,0,0]])
        self.doc = dict(model_sha256="abc", camera_review=self.report,
                        eye_orbit=dict(samples=[[-45,0],[0,0],[45,0]]))

    def check(self, mode):
        bridge._check_camera_review(plan(mode),self.doc)

    def test_choices(self):
        self.check("compare")
        for key,value in (("matched",False),("reopened",False),("applied",True),("decision",""),
                          ("cheeks"," "),("eyes",""),("model_sha256","stale"),("samples",[])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                bridge._check_camera_review(plan("compare"),dict(self.doc,camera_review=dict(self.report,**{key:value})))
        self.report.update(mode="apply",decision="apply",applied=True)
        self.check("apply")
        self.report.update(mode="base",decision="base",applied=False)
        del self.report["samples"]
        self.check("base")

    def test_motion(self):
        for i, row in [(0,[0]*6),(1,[1,.1,0,0,0,0]),(2,[2,0,0,0,0,0]),
                       (2,[2,float("nan"),1,0,0,0]),(2,[1,1,0,0,0,0])]:
            old=self.report["samples"][i]
            self.report["samples"][i]=row
            with self.assertRaises(ValueError):
                self.check("compare")
            self.report["samples"][i]=old

    def test_baseline_and_legacy(self):
        self.report.update(mode="baseline",cheeks=[[i,0,i/20] for i in range(0,101,25)])
        self.check("baseline")
        self.report["cheeks"][1][0]=24
        with self.assertRaises(ValueError):
            self.check("baseline")
        bridge._check_camera_review({"step8_sub":"8-1C"},{})
        with self.assertRaises(ValueError):
            bridge._check_camera_review(dict(plan("apply"),step8_sub="8-1B"),self.doc)
        self.report.update(mode="inspect")
        bridge._check_camera_review(dict(plan("apply"),expression="通常顔のみ"),self.doc)

    def test_math(self):
        axes=((1,0,0),(0,1,0),(0,0,1))
        self.assertEqual(camera.view_angles((1,0,1),axes),(45,0))
        self.assertEqual(camera.view_angles((1,0,0),((0,0,-1),axes[1],axes[0])),(0,0))
        self.assertEqual(camera.weights(-45,0,.6)["AFXF_Design45_R"],.6)
        self.assertFalse(any(camera.weights(0,0).values()))
        for yaw in range(30,91):
            self.assertAlmostEqual(sum(camera.weights(yaw,0).values()),1)
        a={k:{"a":(0,0,0)} for k in camera.REGIONS}
        b=dict(a,cheeks={"a":(3,4,0)})
        self.assertEqual(camera.sample(7,a,b),[7,0,5,0,0,0])
        with self.assertRaises(ValueError):
            camera.sample(7,a,dict(b,jaw={"b":(0,0,0)}))
