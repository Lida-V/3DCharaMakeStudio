import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / "skills/lida-avatar-workflow/scripts/lida_model_tools.py"
spec = importlib.util.spec_from_file_location("lida_model_tools", path)
tools = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tools)


class NeckDesign(unittest.TestCase):
    points = dict(chin=(0, -3, 4), left=(-2, 0, 1), right=(2, 0, -1), crown=(0, 0, 24))

    def test_gap(self):
        r = tools.neck_proportions(self.points, 10)
        self.assertEqual((r["vertical_mm"], r["distance_3d_mm"], r["ratio"]), (40, 50, .2))
        self.assertEqual(r["status"], "reference_required")
        self.assertEqual(tools.measure_neck_design([], None, 1)["status"], "landmarks_required")

    def test_art_direction(self):
        for target, status in [(.19, "within_design_range"), (.08, "review")]:
            r = tools.neck_proportions(self.points, 1, dict(source="sheet", ratio=target, tolerance=.01))
            self.assertEqual(r["status"], status)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            tools.neck_proportions(dict(self.points, crown=self.points["chin"]), 1)
        with self.assertRaises(ValueError):
            tools.neck_proportions(self.points, 1, dict(source="sheet", ratio=.2, tolerance=-1))
