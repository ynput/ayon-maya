"""Tests for `Extract Unreal Skeletal Mesh - Alembic`.

The skeletal mesh instance set holds the `geometry_SET` and `joints_SET`
object sets. Without "Include Parent Hierarchy" the Alembic roots must be
the DAG nodes inside those sets, not the sets themselves.
See: https://github.com/ynput/ayon-maya/issues/430

WARNING: Each test creates a new scene (forcefully), discarding the current
scene. When run in an interactive Maya session with unsaved changes the tests
refuse to run.

Run with `mayapy` of the Maya version you want to test (no AYON needed):

    mayapy tests/client/ayon_maya/plugins/publish/test_extract_unreal_skeletalmesh_abc.py

"""
import os
import sys
import types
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


def _load_module(relative_path, name, stubs):
    path = os.path.join(CLIENT_DIR, *relative_path.split("/"))
    spec = importlib.util.spec_from_file_location(name, path)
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


def _get_stub_modules():
    """Return minimal stand-ins for the modules the extractor imports.

    These are only used when `ayon_maya` is not importable, since those
    modules require a full AYON environment.
    """
    class OptionalPyblishPluginMixin:
        def is_active(self, data):
            return True

    class MayaExtractorPlugin:
        log = logging.getLogger("test_extract_unreal_skeletalmesh_abc")

    @contextlib.contextmanager
    def nullcontext(*args, **kwargs):
        yield

    def get_all_children(nodes, ignore_intermediate_objects=False):
        children = set()
        queue = list(nodes)
        while queue:
            for child in cmds.listRelatives(
                    queue.pop(), children=True, fullPath=True) or []:
                if (
                    ignore_intermediate_objects
                    and cmds.getAttr(child + ".intermediateObject")
                ):
                    continue
                children.add(child)
                queue.append(child)
        return children

    def get_highest_in_hierarchy(nodes):
        nodes = cmds.ls(nodes, long=True, type="dagNode")
        lookup = set(nodes)
        return [
            node for node in nodes
            if not any(
                parent in lookup
                for parent in cmds.listRelatives(
                    node, allParents=True, fullPath=True) or []
            )
        ]

    modules = {
        "ayon_core": {},
        "ayon_core.pipeline": {},
        "ayon_core.pipeline.publish": {
            "OptionalPyblishPluginMixin": OptionalPyblishPluginMixin,
        },
        "ayon_maya": {},
        "ayon_maya.api": {},
        "ayon_maya.api.lib": {
            "evaluation": nullcontext,
            "maintained_selection": nullcontext,
            "suspended_refresh": nullcontext,
            "get_all_children": get_all_children,
            "get_highest_in_hierarchy": get_highest_in_hierarchy,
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
    stubs["ayon_maya.api.alembic"] = _load_module(
        "api/alembic.py", "ayon_maya.api.alembic", stubs)
    return stubs


def _load_extractor():
    try:
        import ayon_maya.api.alembic  # noqa: F401
        stubs = {}
    except ImportError:
        stubs = _get_stub_modules()
    return _load_module(
        "plugins/publish/extract_unreal_skeletalmesh_abc.py",
        "_test_extract_unreal_skeletalmesh_abc",
        stubs,
    )


extract_unreal_skeletalmesh_abc = _load_extractor()


class FakeInstance:
    name = "skeletalMeshMain"

    def __init__(self, data):
        self.data = data

    def __getitem__(self, index):
        return []


class TestExtractUnrealSkeletalMeshAbc(unittest.TestCase):

    def setUp(self):
        cmds.file(new=True, force=True)
        cmds.loadPlugin("AbcExport", quiet=True)
        cmds.loadPlugin("AbcImport", quiet=True)
        self.staging_dir = tempfile.mkdtemp(prefix="test_skeletalmesh_abc_")

        group = cmds.group(empty=True, name="char_GRP")
        geo_group = cmds.group(empty=True, name="geo_GRP", parent=group)
        cmds.parent(cmds.polyCube(name="body_GEO")[0], geo_group)
        cmds.select(clear=True)
        root_joint = cmds.joint(name="root_JNT")
        cmds.joint(name="spine_JNT", position=(0, 1, 0))
        cmds.parent(root_joint, group)
        cmds.skinCluster(
            "|char_GRP|root_JNT", "|char_GRP|geo_GRP|body_GEO",
            toSelectedBones=False)

        geometry_set = cmds.sets("|char_GRP|geo_GRP", name="geometry_SET")
        joints_set = cmds.sets("|char_GRP|root_JNT", name="joints_SET")
        self.instance_data = {
            "setMembers": [geometry_set, joints_set],
            "geometry": ["|char_GRP|geo_GRP"],
            "joints": ["|char_GRP|root_JNT"],
            "frameStart": 1,
            "frameEnd": 1,
        }

    def _extract_and_import(self, include_parent_hierarchy):
        self.instance_data["includeParentHierarchy"] = (
            include_parent_hierarchy)
        instance = FakeInstance(self.instance_data)
        plugin = extract_unreal_skeletalmesh_abc.ExtractUnrealSkeletalMeshAbc()
        plugin.staging_dir = lambda instance: self.staging_dir
        plugin.process(instance)

        representation = instance.data["representations"][0]
        path = os.path.join(
            representation["stagingDir"], representation["files"])
        cmds.file(new=True, force=True)
        cmds.AbcImport(path, mode="import")
        return set(cmds.ls(type="transform", long=True))

    def test_without_parent_hierarchy(self):
        transforms = self._extract_and_import(False)
        self.assertIn("|geo_GRP|body_GEO", transforms)
        self.assertIn("|root_JNT|spine_JNT", transforms)
        self.assertTrue(cmds.listRelatives(
            "|geo_GRP|body_GEO", shapes=True, type="mesh"))

    def test_without_parent_hierarchy_missing_joints(self):
        del self.instance_data["joints"]
        transforms = self._extract_and_import(False)
        self.assertIn("|geo_GRP|body_GEO", transforms)
        self.assertNotIn("|root_JNT|spine_JNT", transforms)

    def test_with_parent_hierarchy(self):
        transforms = self._extract_and_import(True)
        self.assertIn("|char_GRP|geo_GRP|body_GEO", transforms)
        self.assertIn("|char_GRP|root_JNT|spine_JNT", transforms)
        self.assertTrue(cmds.listRelatives(
            "|char_GRP|geo_GRP|body_GEO", shapes=True, type="mesh"))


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
