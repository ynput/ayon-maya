"""Tests for `Extract Arnold Scene Source` node names.

The look assigner applies looks to an `aiStandIn` with `aiSetParameter`
operators whose selections are the node paths from the json sidecar of the
Arnold Scene Source product. Those paths must be the names of the nodes in
the exported `.ass` file, otherwise the look never applies.

WARNING: Each test creates a new scene (forcefully), discarding the current
scene. When run in an interactive Maya session with unsaved changes the tests
refuse to run.

Run with `mayapy` of a Maya version with MtoA installed (no AYON needed):

    mayapy tests/client/ayon_maya/plugins/publish/test_extract_arnold_scene_source.py

"""
import os
import re
import sys
import json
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
EXTRACTOR_PATH = os.path.join(
    REPO_ROOT, "client", "ayon_maya", "plugins", "publish",
    "extract_arnold_scene_source.py")


def _get_stub_modules():
    """Return minimal stand-ins for the modules the extractor imports.

    These are only used when `ayon_maya` is not importable, since those
    modules require a full AYON environment.
    """
    class Plugin:
        log = logging.getLogger("test_extract_arnold_scene_source")

        def staging_dir(self, instance):
            return instance.data["stagingDir"]

    class OptionalPyblishPluginMixin:
        def is_active(self, data):
            return True

    def get_id(node):
        if cmds.attributeQuery("cbId", node=node, exists=True):
            return cmds.getAttr(node + ".cbId")

    @contextlib.contextmanager
    def attribute_values(attr_values):
        original = {attr: cmds.getAttr(attr) for attr in attr_values}
        try:
            for attr, value in attr_values.items():
                cmds.setAttr(attr, value)
            yield
        finally:
            for attr, value in original.items():
                cmds.setAttr(attr, value)

    @contextlib.contextmanager
    def maintained_selection():
        selection = cmds.ls(selection=True, long=True)
        try:
            yield
        finally:
            cmds.select(selection, noExpand=True, replace=True)

    @contextlib.contextmanager
    def delete_after():
        nodes = []
        try:
            yield nodes
        finally:
            nodes = [node for node in nodes if cmds.objExists(node)]
            if nodes:
                cmds.delete(nodes)

    modules = {
        "ayon_core": {},
        "ayon_core.pipeline": {
            "OptionalPyblishPluginMixin": OptionalPyblishPluginMixin},
        "ayon_maya": {},
        "ayon_maya.api": {},
        "ayon_maya.api.lib": {
            "get_id": get_id,
            "attribute_values": attribute_values,
            "maintained_selection": maintained_selection,
            "delete_after": delete_after,
        },
        "ayon_maya.api.plugin": {"MayaExtractorPlugin": Plugin},
    }
    stubs = {}
    for name, attrs in modules.items():
        module = types.ModuleType(name)
        module.__path__ = []
        module.__dict__.update(attrs)
        stubs[name] = module
    stubs["ayon_core"].pipeline = stubs["ayon_core.pipeline"]
    stubs["ayon_maya.api"].lib = stubs["ayon_maya.api.lib"]
    stubs["ayon_maya.api"].plugin = stubs["ayon_maya.api.plugin"]
    return stubs


def _load_extractor():
    try:
        import ayon_maya.api.plugin  # noqa: F401
        stubs = {}
    except ImportError:
        stubs = _get_stub_modules()
    spec = importlib.util.spec_from_file_location(
        "_test_extract_arnold_scene_source", EXTRACTOR_PATH)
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


cmds.loadPlugin("mtoa", quiet=True)
extract_arnold_scene_source = _load_extractor()


class FakeInstance(list):
    """Instance as collected by `Collect Arnold Scene Source`."""
    def __init__(self, members, staging_dir, proxy=None):
        super().__init__(members)
        camera = cmds.ls("perspShape", long=True)[0]
        self.name = "assMain"
        self.data = {
            "members": members,
            "camera": camera,
            "stagingDir": staging_dir,
        }
        if proxy is not None:
            self.data["proxy"] = proxy


def _make_geo(group_name, folder_id):
    """Return the hierarchy of a group with a cube with `cbId`s."""
    group = cmds.group(empty=True, name=group_name)
    cube = cmds.polyCube(name="cube_GEO", constructionHistory=False)[0]
    cmds.parent(cube, group)
    nodes = cmds.ls(group, dag=True, long=True)
    for index, node in enumerate(nodes):
        cmds.addAttr(node, longName="cbId", dataType="string")
        cmds.setAttr(
            node + ".cbId",
            "{}:{}{:04d}".format(folder_id, group_name, index),
            type="string")
    return nodes


def _get_ass_shape_names(path):
    with open(path, "r", errors="ignore") as f:
        content = f.read()
    return re.findall(r"^polymesh\s*\{\s*name (\S+)", content, re.MULTILINE)


def _get_json_shape_paths(path):
    """Return the json sidecar paths of the mesh shapes by `cbId`."""
    with open(path, "r") as f:
        nodes_by_id = json.load(f)
    shape_ids = {
        cmds.getAttr(shape + ".cbId")
        for shape in cmds.ls(type="mesh", long=True)
    }
    return sorted(
        path
        for node_id, paths in nodes_by_id.items()
        if node_id in shape_ids
        for path in paths
    )


class TestExtractArnoldSceneSource(unittest.TestCase):

    def setUp(self):
        cmds.file(new=True, force=True)
        from mtoa.core import createOptions
        createOptions()
        self.staging_dir = tempfile.mkdtemp(prefix="test_extract_ass_")

    def tearDown(self):
        shutil.rmtree(self.staging_dir, ignore_errors=True)

    def _get_files(self, instance, name):
        for representation in instance.data["representations"]:
            if representation["name"] == name:
                return os.path.join(
                    self.staging_dir, representation["files"])
        self.fail("Missing representation: {}".format(name))

    def test_json_paths_match_ass_node_names(self):
        members = _make_geo("model_GRP", "a" * 32)
        instance = FakeInstance(members, self.staging_dir)

        plugin = extract_arnold_scene_source.ExtractArnoldSceneSource()
        plugin.process(instance)

        ass_names = _get_ass_shape_names(self._get_files(instance, "ass"))
        json_paths = _get_json_shape_paths(self._get_files(instance, "json"))
        self.assertEqual(json_paths, ["/model_GRP/cube_GEO/cube_GEOShape"])
        self.assertEqual(sorted(ass_names), json_paths)

    def test_json_paths_match_ass_node_names_with_namespace(self):
        cmds.namespace(add="ns")
        cmds.namespace(set="ns")
        try:
            members = _make_geo("model_GRP", "a" * 32)
        finally:
            cmds.namespace(set=":")
        instance = FakeInstance(members, self.staging_dir)

        plugin = extract_arnold_scene_source.ExtractArnoldSceneSource()
        plugin.process(instance)

        ass_names = _get_ass_shape_names(self._get_files(instance, "ass"))
        json_paths = _get_json_shape_paths(self._get_files(instance, "json"))
        self.assertEqual(
            json_paths, ["/ns:model_GRP/ns:cube_GEO/ns:cube_GEOShape"])
        self.assertEqual(sorted(ass_names), json_paths)

    def test_proxy_json_paths_match_ass_node_names(self):
        members = _make_geo("content_GRP", "a" * 32)
        proxy = _make_geo("proxy_GRP", "b" * 32)
        instance = FakeInstance(members, self.staging_dir, proxy=proxy)

        plugin = extract_arnold_scene_source.ExtractArnoldSceneSourceProxy()
        plugin.process(instance)

        ass_names = _get_ass_shape_names(self._get_files(instance, "ass"))
        proxy_names = _get_ass_shape_names(
            self._get_files(instance, "proxy"))
        json_paths = _get_json_shape_paths(self._get_files(instance, "json"))
        self.assertTrue(json_paths)
        self.assertEqual(sorted(ass_names), json_paths)
        self.assertEqual(sorted(proxy_names), json_paths)
        # Only the original nodes remain after extraction
        self.assertEqual(
            sorted(cmds.ls("cube_GEO", long=True)),
            ["|content_GRP|cube_GEO", "|proxy_GRP|cube_GEO"])

    def test_sequence_export_with_frame_after_ext(self):
        members = _make_geo("model_GRP", "a" * 32)
        instance = FakeInstance(members, self.staging_dir)
        instance.data.update({
            "frameStartHandle": 1001,
            "frameEndHandle": 1004,
            "compressed": False,
        })

        render_globals = {
            "defaultRenderGlobals.animation": 1,
            "defaultRenderGlobals.putFrameBeforeExt": 0,
            "defaultRenderGlobals.outFormatControl": 0,
            "defaultRenderGlobals.periodInExt": 2,
        }
        for attr, value in render_globals.items():
            cmds.setAttr(attr, value)

        plugin = extract_arnold_scene_source.ExtractArnoldSceneSource()
        plugin.process(instance)

        expected_files = [
            "assMain.{}.ass".format(frame) for frame in range(1001, 1005)
        ]
        ass_repre = next(
            repre for repre in instance.data["representations"]
            if repre["name"] == "ass"
        )
        self.assertEqual(ass_repre["files"], expected_files)
        for filename in expected_files:
            self.assertTrue(
                os.path.exists(os.path.join(self.staging_dir, filename)),
                filename,
            )
        for attr, value in render_globals.items():
            self.assertEqual(cmds.getAttr(attr), value, attr)

    def test_sequence_export_compressed_with_no_ext_format(self):
        members = _make_geo("model_GRP", "a" * 32)
        instance = FakeInstance(members, self.staging_dir)
        instance.data.update({
            "frameStartHandle": 1001,
            "frameEndHandle": 1002,
            "compressed": True,
        })

        render_globals = {
            "defaultRenderGlobals.animation": 1,
            "defaultRenderGlobals.putFrameBeforeExt": 0,
            "defaultRenderGlobals.outFormatControl": 1,
        }
        for attr, value in render_globals.items():
            cmds.setAttr(attr, value)

        plugin = extract_arnold_scene_source.ExtractArnoldSceneSource()
        plugin.process(instance)

        expected_files = ["assMain.1001.ass.gz", "assMain.1002.ass.gz"]
        ass_repre = next(
            repre for repre in instance.data["representations"]
            if repre["name"] == "ass"
        )
        self.assertEqual(ass_repre["files"], expected_files)
        for filename in expected_files:
            self.assertTrue(
                os.path.exists(os.path.join(self.staging_dir, filename)),
                filename,
            )
        for attr, value in render_globals.items():
            self.assertEqual(cmds.getAttr(attr), value, attr)


def run():
    """Run the tests and return whether they all passed."""
    if not IS_STANDALONE and cmds.file(query=True, modified=True):
        raise RuntimeError(
            "Current scene has unsaved changes. Save or discard them "
            "before running these tests, since each test creates a new "
            "scene.")
    print("Maya {}, testing: {}".format(
        cmds.about(version=True), extract_arnold_scene_source.__file__))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        TestExtractArnoldSceneSource)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(
        suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run()
    if IS_STANDALONE:
        maya.standalone.uninitialize()
        sys.exit(0 if success else 1)
