"""Run in background Blender. Checks eye_shape on synthetic meshes without saving.

blender -b --factory-startup --python-exit-code 1 --python tests/check_eye_shape_blender.py
"""
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "lida-avatar-workflow" / "scripts"))
import lida_model_tools as tools  # noqa: E402


def mesh(name, points, faces=()):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, [], faces)
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def patch(name, x, y, size):
    corners = [(x - size, y, 1.5 - size), (x + size, y, 1.5 - size), (x + size, y, 1.5 + size), (x - size, y, 1.5 + size)]
    return mesh(name, corners, [(0, 1, 2, 3)])


# Only the geometry hash is under test. The audit itself needs matched socket rims.
tools.audit_eye_meshes_data = lambda *args, **kwargs: {}
eyes = [patch("EyeL", .03, -.05, .01), patch("EyeR", -.03, -.05, .01)]
sockets = [patch("SocketL", .03, -.045, .013), patch("SocketR", -.03, -.045, .013)]
near, far = (0.0, -.055, 1.5), (0.0, -.055, 1.40)
face = mesh("Face", [near, far, (.03, -.06, 1.515), (.05, -.05, 1.42)], [(0, 1, 2), (1, 2, 3)])


def shape(**kw):
    bpy.context.view_layer.update()
    return tools.audit_eye_meshes(eyes, **kw)["eye_shape"]


full = dict(face_object=face, socket_objects=sockets)
base = shape(**full)
assert base["count"] == 18 and len(base["sha256"]) == 64, base
assert shape(face_object=face) is None and shape() is None
face.data.vertices[1].co.z -= .01
assert shape(**full) == base, "mouth or chin edits must not count"
key = face.shape_key_add(name="Basis")
smile = face.shape_key_add(name="smile")
smile.data[0].co.z += .01
smile.value = 1
assert shape(**full) == base, "expression keys must not count"
for obj in (eyes[0], sockets[1], face):
    # Fetch the vertex again after each update: Blender may reallocate the array.
    old = obj.data.vertices[0].co.copy()
    obj.data.vertices[0].co.y += .0002
    assert shape(**full) != base, obj.name
    obj.data.vertices[0].co = old
    assert shape(**full) == base, obj.name
print("EYE_SHAPE_OK")
