# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Lida
"""Run via unittest, or Blender in factory-startup mode for integration tests."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/lida-avatar-workflow/scripts"))
from lida_model_toon import expression_view, palette, toon_candidate
from lida_mouth_topology import mouth_candidate, support_candidate


SKIN = dict(part="Face", evidence="neutral art", albedo="#ffe2c1",
            bands=[[0, "#bf7966"], [.38, "#ffe2c1"]])
HAIR = dict(part="Hair", evidence="side art", albedo="#603322",
            bands=[[0, "#2b1222"], [.18, "#442222"], [.48, "#603322"]],
            gloss=["#d78a60", .3, .4], rim=["#ffeec1", .85])


class RecipeTests(unittest.TestCase):
    def test_palette(self):
        self.assertEqual(palette(SKIN)[1][1], (1, 1, 1))
        self.assertNotEqual(palette(SKIN)[0][1], palette(HAIR)[0][1])
        for changes in ({"bands": [[0, "#112233"], [0, "#334455"]]},
                        {"albedo": "red"}, {"evidence": ""}, {"rim": ["#ff0000", -1]}):
            with self.assertRaises(ValueError):
                palette({**SKIN, **changes})


@unittest.skipUnless("bpy" in sys.modules, "Blender only")
class BlenderTests(unittest.TestCase):
    def test_patch(self):
        import bpy
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=10, y_subdivisions=10, size=2)
        face = bpy.context.object
        for poly in face.data.polygons:
            poly.use_smooth = True
        field = [v.index for v in face.data.vertices if max(abs(v.co.x), abs(v.co.y)) < .8]
        fixed = [v.index for v in face.data.vertices if v.index not in field]
        for name, ids in [("Mouth_Field", field), ("Mouth_Lock", fixed)]:
            face.vertex_groups.new(name=name).add(ids, 1, "REPLACE")
        result = mouth_candidate(face, quads_only=False)
        candidate = bpy.data.objects[result["candidate"]]
        self.assertGreater(result["removed"], 0)
        self.assertEqual(result["before"], len(face.data.vertices))
        self.assertTrue(all(len(f.vertices) in (3, 4) for f in candidate.data.polygons))
        self.assertTrue(candidate.data.has_custom_normals)
        self.assertEqual(len(candidate.data.uv_layers), len(face.data.uv_layers))
        self.assertEqual(len([v for v in candidate.data.vertices if any(g.group == 1 for g in v.groups)]), len(fixed))
        # A round eight-point perimeter can be repartitioned as three quads.
        local = [v for v in face.data.vertices if max(abs(v.co.x), abs(v.co.y)) < .25]
        face.vertex_groups["Mouth_Field"].remove(field)
        face.vertex_groups["Mouth_Field"].add([v.index for v in local], 1, "REPLACE")
        for v in local:
            if v.co.length > .01:
                v.co = v.co.normalized() * .24
        face.data.update()
        result = mouth_candidate(face)
        self.assertEqual(result["removed"], 1)
        self.assertTrue(all(len(f.vertices) == 4 for f in bpy.data.objects[result["candidate"]].data.polygons))
        face.vertex_groups["Mouth_Lock"].add(field, 1, "REPLACE")
        with self.assertRaisesRegex(ValueError, "Protected"):
            mouth_candidate(face)
        face.shape_key_add(name="Basis")
        with self.assertRaisesRegex(ValueError, "Inspect only"):
            mouth_candidate(face)

    def test_support_loop(self):
        import bpy
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8)
        face = bpy.context.object
        mesh = face.data
        for poly in mesh.polygons:
            poly.use_smooth = True
        edges = [e.index for e in mesh.edges if min(mesh.vertices[i].co.z for i in e.vertices) < .2
                 < max(mesh.vertices[i].co.z for i in e.vertices)]
        field = {i for e in edges for i in mesh.edges[e].vertices}
        fixed = set(range(len(mesh.vertices))) - field
        face.vertex_groups.new(name="Mouth_Field").add(list(field), 1, "REPLACE")
        lock = face.vertex_groups.new(name="Mouth_Lock")
        lock.add(list(fixed), 1, "REPLACE")
        before = len(mesh.vertices)
        with self.assertRaisesRegex(ValueError, "opposite"):
            support_candidate(face, edges[1:])
        result = support_candidate(face, edges)
        out = bpy.data.objects[result["candidate"]].data
        self.assertEqual(len(mesh.vertices), before)
        self.assertEqual(len(out.vertices), before + 12)
        self.assertEqual(len(out.polygons), len(mesh.polygons) + 12)
        self.assertEqual(len(mesh.uv_layers), len(out.uv_layers))
        self.assertTrue(out.has_custom_normals)
        self.assertTrue(all((out.vertices[i].co - mesh.vertices[i].co).length < 1e-7 for i in fixed))
        lock.add(list(field), 1, "REPLACE")
        with self.assertRaisesRegex(ValueError, "Protected"):
            support_candidate(face, edges)
        face.shape_key_add(name="Basis")
        with self.assertRaisesRegex(ValueError, "Inspect only"):
            support_candidate(face, edges)

    def test_shaders(self):
        import bpy
        bpy.ops.mesh.primitive_uv_sphere_add()
        obj = bpy.context.object
        mat = bpy.data.materials.new("Original")
        for _ in range(3):
            obj.data.materials.append(mat)
        src = mat.node_tree.nodes.new("ShaderNodeTexImage")
        base = mat.node_tree.nodes.get("Principled BSDF")
        mat.node_tree.links.new(src.outputs[0], base.inputs["Base Color"])
        result = toon_candidate(obj, "Example", {0: SKIN, 1: HAIR})
        copy = bpy.data.objects[result["candidate"]]
        a, b, c = copy.data.materials
        self.assertNotEqual(a,b)
        cache = {}
        copy.material_slots[1].link = "OBJECT"
        copy.material_slots[1].material = b
        for mode in ("clay", "wire", "toon"):
            with self.assertRaisesRegex(RuntimeError, "interrupt"):
                with expression_view(copy, mode, cache=cache):
                    self.assertEqual(copy.material_slots[0].material, a if mode == "toon" else cache[mode])
                    self.assertEqual(copy.material_slots[2].material, mat)
                    self.assertEqual(copy.data.materials[0], a)
                    raise RuntimeError("interrupt")
            self.assertEqual([(s.link, s.material) for s in copy.material_slots],
                             [("DATA", a), ("OBJECT", b), ("DATA", mat)])
        with self.assertRaises(ValueError):
            with expression_view(obj, "clay"):
                self.fail("Original has no target shader")
        self.assertEqual(c, mat)
        self.assertTrue(all(m == mat for m in obj.data.materials))
        for new in [a, b]:
            tree = new.node_tree
            self.assertEqual(tree.get_output_node("EEVEE").inputs[0].links[0].from_node.type, "EMISSION")
            self.assertIn("toon_recipe", new)
            paint = next(n for n in tree.nodes if n.label.startswith("Original albedo"))
            self.assertEqual(paint.inputs[1].links[0].from_node.type, "TEX_IMAGE")
        self.assertGreater(len(b.node_tree.nodes), len(a.node_tree.nodes))
        base.inputs["Alpha"].default_value = .08
        with self.assertRaisesRegex(ValueError, "transparent"):
            toon_candidate(obj, "Example", {0: SKIN})


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        raise RuntimeError("Mouth and toon test failed")
