"""Tests for `Extract Camera (Alembic)`.

A camera that shares a group with other geometry must export with the
camera baked to world space instead of failing on an "ancestor
relationship" between the export roots.
See: https://github.com/ynput/ayon-maya/issues/155

WARNING: Each test creates a new scene (forcefully), discarding the current
scene. When run in an interactive Maya session with unsaved changes the tests
refuse to run.

Run with `mayapy` of the Maya version you want to test (no AYON needed):

    mayapy tests/client/ayon_maya/plugins/publish/test_extract_camera_alembic.py

"""
import os
import sys
import types
import shutil
import logging
import tempfile
import unittest
import contextlib
import importlib.util

import maya.standalone
from maya import cmds

IS_STANDALONE = not hasattr(cmds, "about")
if IS_STANDALONE:
    maya.standalone.initialize()


REPO_ROOT = os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "..", ".."))
CLIENT_DIR = os.path.join(REPO_ROOT, "client", "ayon_maya")


def _get_stub_modules():
    """Return minimal stand-ins for the modules the extractor imports.

    These are only used when `ayon_maya` is not importable, since those
    modules require a full AYON environment.
    """
    class OptionalPyblishPluginMixin:
        def is_active(self, data):
            return True

    class MayaExtractorPlugin:
        log = logging.getLogger("test_extract_camera_alembic")

    @contextlib.contextmanager
    def nullcontext(*args, **kwargs):
        yield

    modules = {
        "ayon_core": {},
        "ayon_core.pipeline": {
            "OptionalPyblishPluginMixin": OptionalPyblishPluginMixin,
        },
        "ayon_maya": {},
        "ayon_maya.api": {},
        "ayon_maya.api.lib": {
            "evaluation": nullcontext,
            "maintained_selection": nullcontext,
            "suspended_refresh": nullcontext,
        },
        "ayon_maya.api.plugin": {
            "MayaExtractorPlugin": MayaExtractorPlugin,
        },
    }
    stubs = {}
    for name, attrs in modules.items():
        module = types.ModuleType(name)
        module.__path__ = []
        module.__dict__.update(attrs)
        stubs[name] = module
    stubs["ayon_maya.api"].lib = stubs["ayon_maya.api.lib"]
    stubs["ayon_maya.api"].plugin = stubs["ayon_maya.api.plugin"]
    return stubs


def _load_extractor():
    try:
        import ayon_maya.api.plugin  # noqa: F401
        stubs = {}
    except ImportError:
        stubs = _get_stub_modules()

    path = os.path.join(
        CLIENT_DIR, "plugins", "publish", "extract_camera_alembic.py")
    spec = importlib.util.spec_from_file_location(
        "_test_extract_camera_alembic", path)
    module = importlib.util.module_from_spec(spec)
    previous = {key: sys.modules.get(key) for key in stubs}
    sys.modules.update(stubs)
    try:
        spec.loader.exec_module(module)
    finally:
        for key, value in previous.items():
            if value is None:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = value
    return module


extract_camera_alembic = _load_extractor()


class InstanceData(dict):
    """Instance data that can be called like `pyblish` instance data."""
    def __call__(self, key, default=None):
        return self.get(key, default)


class FakeInstance:
    name = "matchmoveMain"

    def __init__(self, members):
        self.data = InstanceData({
            "setMembers": members,
            "frameStartHandle": 1,
            "frameEndHandle": 2,
            "step": 1.0,
        })


class TestExtractCameraAlembic(unittest.TestCase):

    def setUp(self):
        cmds.file(new=True, force=True)
        cmds.loadPlugin("AbcExport", quiet=True)
        cmds.loadPlugin("AbcImport", quiet=True)
        self.staging_dir = tempfile.mkdtemp(prefix="test_camera_abc_")
        self.addCleanup(shutil.rmtree, self.staging_dir, ignore_errors=True)
        self.addCleanup(cmds.file, new=True, force=True)

        group = cmds.group(empty=True, name="matchmove_GRP")
        cameras_group = cmds.group(empty=True, name="cameras_GRP",
                                   parent=group)
        camera = cmds.camera()[0]
        cmds.parent(camera, cameras_group)
        cmds.rename("|matchmove_GRP|cameras_GRP|" + camera, "shot_CAM")
        self.geo_group = cmds.group(empty=True, name="geo_GRP", parent=group)
        cube = cmds.polyCube(name="tracked_GEO")[0]
        cmds.parent(cube, self.geo_group)
        cmds.setAttr(group + ".translateX", 10)

    def _extract_and_import(self, members):
        instance = FakeInstance(members)
        plugin = extract_camera_alembic.ExtractCameraAlembic()
        plugin.staging_dir = lambda instance: self.staging_dir
        plugin.process(instance)

        representation = instance.data["representations"][0]
        path = os.path.join(
            representation["stagingDir"], representation["files"])
        cmds.file(new=True, force=True)
        cmds.AbcImport(path, mode="import")

    def _assert_world_position(self, node, expected):
        position = cmds.xform(node, query=True, worldSpace=True,
                              translation=True)
        for value, expected_value in zip(position, expected):
            self.assertAlmostEqual(value, expected_value, places=4)

    def test_camera_and_geometry_in_one_group(self):
        self._extract_and_import(["|matchmove_GRP"])

        self.assertTrue(cmds.objExists("|shot_CAM"))
        self._assert_world_position("|shot_CAM", (10, 0, 0))
        self.assertTrue(cmds.objExists("|geo_GRP|tracked_GEO"))
        self._assert_world_position("|geo_GRP|tracked_GEO", (10, 0, 0))

    def test_camera_only_group(self):
        cmds.delete(self.geo_group)
        self._extract_and_import(["|matchmove_GRP"])

        self.assertTrue(cmds.objExists("|shot_CAM"))
        self._assert_world_position("|shot_CAM", (10, 0, 0))
        self.assertFalse(cmds.ls(type="mesh"))


if __name__ == "__main__":
    if not IS_STANDALONE and cmds.file(query=True, modified=True):
        raise RuntimeError(
            "Current scene has unsaved changes. Save or discard them before "
            "running these tests, since each test forcefully creates a new "
            "scene."
        )
    result = unittest.main(argv=[sys.argv[0], "-v"], exit=False).result
    if IS_STANDALONE:
        maya.standalone.uninitialize()
    sys.exit(0 if result.wasSuccessful() else 1)
