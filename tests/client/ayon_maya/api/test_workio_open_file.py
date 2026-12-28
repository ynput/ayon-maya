"""Tests for `ayon_maya.api.workio.open_file` and Maya's File > Open options.

A regular open must not depend on the user's File > Open options. Only an
interactive open follows them, like Maya's File > Open, see:
https://github.com/ynput/ayon-maya/issues/551

The Preload Reference Editor dialog itself needs Maya's UI, it is replaced
by a stub that picks the references to load.

WARNING: Each test opens scenes (forcefully), discarding the current scene.
When run in an interactive Maya session with unsaved changes the tests
refuse to run.

`ayon_maya` and `ayon_core` must be importable: run it from Maya launched
via AYON, or with `mayapy` and the `client` folders of both addons (and their
dependencies) on `PYTHONPATH`. No AYON server connection is needed.

    mayapy tests/client/ayon_maya/api/test_workio_open_file.py

"""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import maya.standalone
from maya import cmds

IS_STANDALONE = not hasattr(cmds, "about")
if IS_STANDALONE:
    maya.standalone.initialize()

from ayon_maya.api import workio  # noqa: E402

FILE_OPEN_OPTION_VARS = (
    "fileSelPreload",
    "fileOpenRefLoadSetting",
    "fileExecuteSN",
    "fileIgnoreVersion",
    "fileOpenReserveNamespaces",
)


def _loaded_references():
    return {
        node: cmds.referenceQuery(node, isLoaded=True)
        for node in cmds.ls(type="reference")
        if node != "sharedReferenceNode"
    }


class TestOpenFile(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not IS_STANDALONE and cmds.file(query=True, modified=True):
            raise RuntimeError(
                "Current scene has unsaved changes. Save or discard them "
                "before running these tests, as they open scenes.")

        cls.root = tempfile.mkdtemp(prefix="ayon_maya_open_file_")
        asset = cls._path("asset.ma")
        cmds.file(new=True, force=True)
        cmds.polyCube(name="cube")
        cls._save(asset)

        cmds.file(new=True, force=True)
        cmds.file(asset, reference=True, namespace="a")
        cmds.file(asset, reference=True, namespace="b")
        cls.scene = cls._save(cls._path("scene.ma"))

        cmds.file(new=True, force=True)
        cmds.polySphere(name="ball")
        cls.scene_without_references = cls._save(cls._path("plain.ma"))

    @classmethod
    def tearDownClass(cls):
        cmds.file(new=True, force=True)
        shutil.rmtree(cls.root, ignore_errors=True)

    @classmethod
    def _path(cls, name):
        return os.path.join(cls.root, name).replace("\\", "/")

    @staticmethod
    def _save(path):
        cmds.file(rename=path)
        cmds.file(save=True, type="mayaAscii")
        return path

    def setUp(self):
        self._option_vars = {
            name: cmds.optionVar(query=name)
            for name in FILE_OPEN_OPTION_VARS
            if cmds.optionVar(exists=name)
        }
        for name in FILE_OPEN_OPTION_VARS:
            cmds.optionVar(remove=name)
        cmds.file(new=True, force=True)

    def tearDown(self):
        for name in FILE_OPEN_OPTION_VARS:
            cmds.optionVar(remove=name)
        for name, value in self._option_vars.items():
            flag = "stringValue" if isinstance(value, str) else "intValue"
            cmds.optionVar(**{flag: (name, value)})

    def _set_file_open_options(self):
        cmds.optionVar(intValue=("fileSelPreload", 1))
        cmds.optionVar(stringValue=("fileOpenRefLoadSetting", "none"))
        cmds.optionVar(intValue=("fileExecuteSN", 0))
        cmds.optionVar(intValue=("fileIgnoreVersion", 1))
        cmds.optionVar(intValue=("fileOpenReserveNamespaces", 1))

    def test_open_ignores_file_open_options(self):
        self._set_file_open_options()
        with mock.patch.object(
            workio, "_show_preload_reference_editor"
        ) as show_editor:
            workio.open_file(self.scene)
        show_editor.assert_not_called()
        self.assertEqual(cmds.file(query=True, sceneName=True), self.scene)
        self.assertEqual(_loaded_references(), {"aRN": True, "bRN": True})

    def test_file_open_preferences(self):
        self.assertEqual(workio._get_file_open_preferences(), {})

        self._set_file_open_options()
        self.assertEqual(workio._get_file_open_preferences(), {
            "executeScriptNodes": False,
            "ignoreVersion": True,
            "loadReferenceDepth": "none",
            "reserveNamespaces": True,
        })

        cmds.optionVar(stringValue=("fileOpenRefLoadSetting", "default"))
        self.assertNotIn(
            "loadReferenceDepth", workio._get_file_open_preferences())

    def test_preload_opens_picked_references(self):
        def pick_references(filepath):
            self.assertEqual(filepath, self.scene)
            # The scene itself is setting "0", its references follow
            cmds.selLoadSettings("1", edit=True, deferReference=True)
            return True

        with mock.patch.object(
            workio, "_show_preload_reference_editor",
            side_effect=pick_references,
        ):
            result = workio._open_file_with_preload(self.scene, {})
        self.assertEqual(result, self.scene)
        self.assertEqual(_loaded_references(), {"aRN": False, "bRN": True})

    def test_preload_starts_from_reference_load_setting(self):
        with mock.patch.object(
            workio, "_show_preload_reference_editor", return_value=True
        ):
            workio._open_file_with_preload(
                self.scene, {"loadReferenceDepth": "none"})
        self.assertEqual(_loaded_references(), {"aRN": False, "bRN": False})

    def test_preload_cancel_keeps_current_scene(self):
        workio.open_file(self.scene_without_references)
        with mock.patch.object(
            workio, "_show_preload_reference_editor", return_value=False
        ):
            result = workio._open_file_with_preload(self.scene, {})
        self.assertIsNone(result)
        self.assertEqual(
            cmds.file(query=True, sceneName=True),
            self.scene_without_references,
        )

    def test_preload_without_references_skips_editor(self):
        with mock.patch.object(
            workio, "_show_preload_reference_editor"
        ) as show_editor:
            result = workio._open_file_with_preload(
                self.scene_without_references, {})
        show_editor.assert_not_called()
        self.assertEqual(result, self.scene_without_references)


def run():
    """Run the tests and return whether they all passed."""
    print("Maya {}, testing: {}".format(
        cmds.about(version=True), workio.__file__))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestOpenFile)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(
        suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run()
    if IS_STANDALONE:
        maya.standalone.uninitialize()
        sys.exit(0 if success else 1)
