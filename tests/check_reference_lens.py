"""Run in background Blender on the bundled reference, without saving."""
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/lida-avatar-workflow/scripts"))
from lida_face_form import lens_candidate, _world

for side in ("L", "R"):
    eye = bpy.data.objects["L1 | Sclera." + side]
    before, _ = _world(eye)
    keys = eye.data.shape_keys
    report = lens_candidate(eye, .15, .03)
    lens = bpy.data.objects[report["candidate"]]
    after, _ = _world(lens)
    np.testing.assert_array_equal(before, _world(eye)[0])
    np.testing.assert_allclose(np.linalg.norm(after - before, axis=1), .15, atol=.0001)
    assert len(lens.data.polygons) == len(eye.data.polygons)
    assert len(lens.data.shape_keys.key_blocks) == len(keys.key_blocks) + 1
    assert len(lens.data.shape_keys.animation_data.drivers) == len(keys.animation_data.drivers)
    for key in keys.key_blocks:
        original = np.array([v.co[:] for v in key.data])
        current = np.array([v.co[:] for v in lens.data.shape_keys.key_blocks[key.name].data])
        basis = np.array([v.co[:] for v in keys.reference_key.data])
        copy_basis = np.array([v.co[:] for v in lens.data.shape_keys.reference_key.data])
        np.testing.assert_allclose(current - copy_basis, original - basis, atol=1e-6)
    print(side, len(before), "vertices,", len(keys.key_blocks), "relative keys OK")
