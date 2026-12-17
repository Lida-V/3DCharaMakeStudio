"""Test macOS branches without opening Finder or starting Blender."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "bridge") not in sys.path:
    sys.path.insert(0, str(ROOT / "bridge"))

import chara_bridge as cb


class MacBridgeTests(unittest.TestCase):
    def test_launcher(self):
        script = (ROOT / "start-bridge.command").read_bytes()
        self.assertTrue(script.startswith(b"#!/bin/sh\n"))
        self.assertNotIn(b"\r", script)

    @patch.object(sys, "platform", "darwin")
    @patch.object(cb._infheart.shutil, "which", return_value=None)
    def test_blender_bundle_and_override(self, _which):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            app = home / "Applications/Blender 5.3.app"
            custom = home / "制作 ツール/Blender.app"
            executable = Path("Contents/MacOS/Blender")
            for bundle in (app, custom):
                (bundle / executable).parent.mkdir(parents=True)
                (bundle / executable).touch(mode=0o755)
            with patch.object(Path, "home", return_value=home):
                self.assertIn(app, list(cb._infheart._mac_blender_apps()))
            with patch.object(cb._infheart, "_mac_blender_apps", return_value=[app]):
                for setting, expected in [("", app), (str(custom), custom),
                                          (str(custom / executable), custom)]:
                    with patch.object(cb, "_settings", return_value={"blender": setting}):
                        self.assertEqual(cb._infheart.find_blender(), expected / executable)

    @patch.object(sys, "platform", "darwin")
    @patch.object(subprocess, "run")
    def test_folder_picker(self, run):
        for path in ("/Users/Shared/制作 テスト/", ""):
            run.return_value = subprocess.CompletedProcess([], 0, (path + "\n").encode())
            self.assertEqual(cb.pick_folder(), {"path": path})
            self.assertEqual(run.call_args.args[0][:2], ["/usr/bin/osascript", "-e"])
            self.assertIn("on error number -128", run.call_args.args[0][2])
        run.return_value = subprocess.CompletedProcess([], 1)
        with self.assertRaises(RuntimeError):
            cb.pick_folder()

    @patch.object(cb, "all_reqs", return_value=[])
    def test_finder_files_are_not_assets(self, _reqs):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            for name in ("model.glb", "._model.glb", "__MACOSX/copy.glb", ".DS_Store",
                         "face.png", "._face.png", "__MACOSX/face.png"):
                path = folder / name
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(os.fsencode(name))
            self.assertEqual(cb.scan_path({"path": d})["counts"], {".glb": 1})
            self.assertEqual(cb.scan_path({"path": d, "kind": "ref"})["counts"], {".png": 1})
            with patch.object(cb, "SESSION_WORKSPACE", folder):
                models = cb.list_workspace_models()["models"]
                self.assertEqual([m["name"] for m in models], ["model.glb"])
