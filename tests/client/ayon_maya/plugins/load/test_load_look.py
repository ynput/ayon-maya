"""Tests for updating a look with the Maya `LookLoader`.

Shader assignments of a look are reference edits on the look reference. When
the new look version renames a shading engine those edits fail, and the
loader re-applies the shaders from the relationships of the new version.

Requires an environment where `ayon_maya` is importable, e.g. `mayapy` with
the environment of a Maya launched via AYON, or Maya's Script Editor:

    import runpy
    runpy.run_path(
        r"path/to/ayon-maya/tests/client/ayon_maya/plugins/load/test_load_look.py",
        run_name="__main__"
    )

No AYON server connection is needed. Without `ayon_maya` the tests are
skipped.

WARNING: Each test creates a new scene (forcefully), discarding the current
scene. When run in an interactive Maya session with unsaved changes the tests
refuse to run.

"""
import importlib.util
import json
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

try:
    import ayon_maya
    from ayon_maya.api import lib
except ImportError:
    ayon_maya = lib = None

FOLDER_ID = "0123456789abcdef0123456789abcdef"
MESH_ID = FOLDER_ID + ":000000000001"
NAMESPACE = "look_01_"


def _load_look_loader_module():
    """Return the `load_look` plugin module of the session's `ayon_maya`."""
    path = os.path.join(
        os.path.dirname(ayon_maya.__file__),
        "plugins", "load", "load_look.py"
    )
    spec = importlib.util.spec_from_file_location("_test_load_look", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipIf(ayon_maya is None, "ayon_maya is not importable")
class TestLookLoaderUpdate(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not IS_STANDALONE and cmds.file(query=True, modified=True):
            raise RuntimeError(
                "Current scene has unsaved changes. Save or discard them "
                "before running these tests, as they create new scenes.")
        cls.load_look = _load_look_loader_module()

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="ayon_maya_test_load_look_")

    def tearDown(self):
        cmds.file(new=True, force=True)
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def write_look(self, name, shading_engine):
        """Write a look version with a single shading engine.

        Returns:
            tuple[str, str]: Paths to the look scene and relationships json.
        """
        shading_engine_id = "{}:{}".format(FOLDER_ID, shading_engine)
        cmds.file(new=True, force=True)
        shader = cmds.shadingNode("lambert", asShader=True)
        sg = cmds.sets(
            name=shading_engine, renderable=True, noSurfaceShader=True,
            empty=True)
        cmds.connectAttr(shader + ".outColor", sg + ".surfaceShader")
        lib.set_id(sg, shading_engine_id)

        path = os.path.join(self.tmpdir, name + ".ma").replace("\\", "/")
        cmds.file(rename=path)
        cmds.file(save=True, type="mayaAscii")

        json_path = os.path.join(self.tmpdir, name + ".json")
        with open(json_path, "w") as f:
            json.dump({
                "attributes": [],
                "relationships": {
                    shading_engine: {
                        "uuid": shading_engine_id,
                        "members": [{"name": "pCubeShape1", "uuid": MESH_ID}]
                    }
                }
            }, f)
        return path, json_path

    def create_scene_with_look(self, look_path, shading_engine):
        """Create a mesh with the referenced look assigned to it.

        Returns:
            tuple[str, str]: The mesh shape and the look container.
        """
        cmds.file(new=True, force=True)
        transform = cmds.polyCube(name="pCube1")[0]
        shape = cmds.listRelatives(transform, shapes=True, fullPath=True)[0]
        lib.set_id(shape, MESH_ID)

        cmds.file(look_path, reference=True, namespace=NAMESPACE)
        reference_node = cmds.referenceQuery(look_path, referenceNode=True)
        cmds.sets(shape, forceElement=NAMESPACE + ":" + shading_engine)
        container = cmds.sets(reference_node, name="look_CON")
        return shape, container

    def update(self, container, look_path, json_path):
        """Run `LookLoader.update` to the given look version.

        Returns:
            mock.MagicMock: The mocked failed edits message box.
        """
        loader_cls = self.load_look.LookLoader
        context = {
            "project": {"name": "test_project"},
            "representation": {"id": "1" * 32, "name": "ma"},
            "version": {"id": "2" * 32},
        }
        with mock.patch.object(
            loader_cls, "filepath_from_context", return_value=look_path
        ), mock.patch.object(
            loader_cls, "prepare_root_value",
            side_effect=lambda file_url, project_name: file_url
        ), mock.patch.object(
            self.load_look, "get_representation_by_name", return_value={}
        ), mock.patch.object(
            self.load_look, "get_representation_path_by_project",
            return_value=json_path
        ), mock.patch.object(
            self.load_look, "ScrollMessageBox"
        ) as message_box:
            loader_cls().update({"objectName": container}, context)
        return message_box

    def assigned_shading_engines(self, shape):
        return cmds.listConnections(shape, type="shadingEngine") or []

    def test_update_same_shading_engine(self):
        v1_path, _ = self.write_look("look_v001", "lambert2SG")
        v2_path, v2_json = self.write_look("look_v002", "lambert2SG")
        shape, container = self.create_scene_with_look(v1_path, "lambert2SG")

        message_box = self.update(container, v2_path, v2_json)

        message_box.assert_not_called()
        self.assertEqual(
            self.assigned_shading_engines(shape),
            [NAMESPACE + ":lambert2SG"])

    def test_update_renamed_shading_engine(self):
        v1_path, _ = self.write_look("look_v001", "blinn1SG")
        v2_path, v2_json = self.write_look("look_v002", "lambert2SG")
        shape, container = self.create_scene_with_look(v1_path, "blinn1SG")

        message_box = self.update(container, v2_path, v2_json)

        message_box.assert_called_once()
        self.assertEqual(
            self.assigned_shading_engines(shape),
            [NAMESPACE + ":lambert2SG"])


def run():
    """Run the tests and return whether they all passed."""
    print("Maya {}, testing: {}".format(
        cmds.about(version=True),
        ayon_maya.__file__ if ayon_maya else "(ayon_maya not importable)"))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        TestLookLoaderUpdate)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(
        suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run()
    if IS_STANDALONE:
        maya.standalone.uninitialize()
        sys.exit(0 if success else 1)
