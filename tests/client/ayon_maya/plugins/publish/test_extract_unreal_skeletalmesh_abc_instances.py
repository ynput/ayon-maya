"""Tests for `Extract Unreal Skeletal Mesh - Alembic`.

Every instance of an instanced mesh must be exported with its mesh, not
as an empty transform.
See: https://github.com/ynput/ayon-maya/issues/430

WARNING: Each test creates a new scene (forcefully), discarding the current
scene. When run in an interactive Maya session with unsaved changes the tests
refuse to run.

Run with `mayapy` of the Maya version you want to test (no AYON needed):

    mayapy tests/client/ayon_maya/plugins/publish/test_extract_unreal_skeletalmesh_abc_instances.py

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


class TestExtractUnrealSkeletalMeshAbcInstances(unittest.TestCase):

    def setUp(self):
        cmds.file(new=True, force=True)
        cmds.loadPlugin("AbcExport", quiet=True)
        cmds.loadPlugin("AbcImport", quiet=True)
        self.staging_dir = tempfile.mkdtemp(prefix="test_skeletalmesh_abc_")
        self.addCleanup(shutil.rmtree, self.staging_dir, ignore_errors=True)
        self.addCleanup(cmds.file, new=True, force=True)

        group = cmds.group(empty=True, name="char_GRP")
        geo_group = cmds.group(empty=True, name="geo_GRP", parent=group)
        cmds.parent(cmds.polyCube(name="body_GEO")[0], geo_group)
        cmds.parent(cmds.polyCube(name="prop_GEO")[0], geo_group)
        cmds.instance("|char_GRP|geo_GRP|prop_GEO", name="propInstance_GEO")
        cmds.select(clear=True)
        root_joint = cmds.joint(name="root_JNT")
        cmds.joint(name="spine_JNT", position=(0, 1, 0))
        cmds.parent(root_joint, group)
        cmds.skinCluster(
            "|char_GRP|root_JNT", "|char_GRP|geo_GRP|body_GEO",
            toSelectedBones=False)

    def _extract_and_import(self, geometry):
        instance = FakeInstance({
            "includeParentHierarchy": True,
            "geometry": geometry,
            "joints": ["|char_GRP|root_JNT"],
            "frameStart": 1,
            "frameEnd": 1,
        })
        plugin = extract_unreal_skeletalmesh_abc.ExtractUnrealSkeletalMeshAbc()
        plugin.staging_dir = lambda instance: self.staging_dir
        plugin.process(instance)

        representation = instance.data["representations"][0]
        path = os.path.join(
            representation["stagingDir"], representation["files"])
        cmds.file(new=True, force=True)
        cmds.AbcImport(path, mode="import")

    def _assert_meshes(self):
        for name in ("body_GEO", "prop_GEO", "propInstance_GEO"):
            node = "|char_GRP|geo_GRP|" + name
            self.assertTrue(cmds.objExists(node), node)
            self.assertTrue(
                cmds.listRelatives(node, shapes=True, type="mesh"), node)

    def test_instanced_mesh_in_geometry_group(self):
        self._extract_and_import(["|char_GRP|geo_GRP"])
        self._assert_meshes()

    def test_instanced_mesh_in_geometry_set(self):
        self._extract_and_import([
            "|char_GRP|geo_GRP|body_GEO",
            "|char_GRP|geo_GRP|prop_GEO",
            "|char_GRP|geo_GRP|propInstance_GEO",
        ])
        self._assert_meshes()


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
