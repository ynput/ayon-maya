"""Tests for `Collect Arnold Scene Source` with legacy object sets.

Instances made before the Arnold Scene Source rework hold a `content_SET`
and a `proxy_SET` instead of the nodes themselves. The members of the
content set must be collected as the instance members, otherwise the
extraction has nothing to export.
See: https://github.com/ynput/ayon-maya/issues/224

WARNING: Each test creates a new scene (forcefully), discarding the current
scene. When run in an interactive Maya session with unsaved changes the tests
refuse to run.

Run with `mayapy` of the Maya version you want to test (no AYON needed):

    mayapy tests/client/ayon_maya/plugins/publish/test_collect_arnold_scene_source.py

"""
import os
import sys
import types
import logging
import unittest
import importlib.util

import maya.standalone
from maya import cmds

IS_STANDALONE = not hasattr(cmds, "about")
if IS_STANDALONE:
    maya.standalone.initialize()


REPO_ROOT = os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "..", ".."))
COLLECTOR_PATH = os.path.join(
    REPO_ROOT, "client", "ayon_maya", "plugins", "publish",
    "collect_arnold_scene_source.py")


def _get_stub_modules():
    """Return minimal stand-ins for the modules the collector imports.

    These are only used when `ayon_maya` is not importable, since those
    modules require a full AYON environment.
    """
    class Plugin:
        log = logging.getLogger("test_collect_arnold_scene_source")

    def get_all_children(nodes):
        return cmds.listRelatives(
            nodes, allDescendents=True, fullPath=True) or []

    modules = {
        "pyblish": {},
        "pyblish.api": {"CollectorOrder": 0},
        "ayon_maya": {},
        "ayon_maya.api": {},
        "ayon_maya.api.lib": {"get_all_children": get_all_children},
        "ayon_maya.api.plugin": {"MayaInstancePlugin": Plugin},
    }
    stubs = {}
    for name, attrs in modules.items():
        module = types.ModuleType(name)
        module.__path__ = []
        module.__dict__.update(attrs)
        stubs[name] = module
    stubs["ayon_maya.api"].lib = stubs["ayon_maya.api.lib"]
    stubs["ayon_maya.api"].plugin = stubs["ayon_maya.api.plugin"]
    stubs["pyblish"].api = stubs["pyblish.api"]
    return stubs


def _load_collector():
    try:
        import ayon_maya.api.plugin  # noqa: F401
        stubs = {}
    except ImportError:
        stubs = _get_stub_modules()
    spec = importlib.util.spec_from_file_location(
        "_test_collect_arnold_scene_source", COLLECTOR_PATH)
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


collect_arnold_scene_source = _load_collector()


class FakeInstance(list):
    """Instance as filled by `Collect Instances` (members and DAG children)."""
    def __init__(self, instance_set):
        members = cmds.ls(cmds.sets(instance_set, query=True), long=True)
        dag_members = cmds.ls(members, type="dagNode", long=True)
        children = cmds.listRelatives(
            dag_members, allDescendents=True, fullPath=True) or []
        super().__init__(set(members) | set(children))
        self.data = {"setMembers": members}


def _make_geo(group_name, cube_name):
    cube = cmds.polyCube(name=cube_name, constructionHistory=False)[0]
    group = cmds.group(cube, name=group_name)
    return cmds.ls(group, long=True)[0]


def _hierarchy(node):
    return sorted(
        [node] + cmds.listRelatives(node, allDescendents=True, fullPath=True)
    )


class TestCollectArnoldSceneSource(unittest.TestCase):

    def setUp(self):
        cmds.file(new=True, force=True)

    def _collect(self, instance_set):
        instance = FakeInstance(instance_set)
        plugin = collect_arnold_scene_source.CollectArnoldSceneSource()
        plugin.process(instance)
        return instance

    def test_legacy_content_and_proxy_sets(self):
        content_geo = _make_geo("content_GRP", "cube")
        proxy_geo = _make_geo("proxy_GRP", "cube")
        other_geo = _make_geo("other_GRP", "cube")
        instance_set = cmds.sets(name="assMain", empty=True)
        content_set = cmds.sets(
            content_geo, name="assMain_content_SET")
        proxy_set = cmds.sets(proxy_geo, name="assMain_proxy_SET")
        other_set = cmds.sets(other_geo, name="other_SET")
        cmds.sets(
            [content_set, proxy_set, other_set], forceElement=instance_set)

        instance = self._collect(instance_set)

        self.assertEqual(
            sorted(instance.data["members"]), _hierarchy(content_geo))
        self.assertEqual(
            sorted(instance.data["proxy"]), _hierarchy(proxy_geo))
        self.assertEqual(
            sorted(cmds.ls(instance, type="dagNode", long=True)),
            _hierarchy(content_geo))

    def test_legacy_content_set_and_nodes_in_instance_set(self):
        content_geo = _make_geo("content_GRP", "cube")
        instance_set = cmds.sets(content_geo, name="assMain")
        content_set = cmds.sets(content_geo, name="assMain_content_SET")
        cmds.sets(content_set, forceElement=instance_set)

        instance = self._collect(instance_set)

        self.assertEqual(
            sorted(instance.data["members"]), _hierarchy(content_geo))
        self.assertEqual(
            sorted(cmds.ls(instance, type="dagNode", long=True)),
            _hierarchy(content_geo))
        self.assertEqual(len(instance), len(set(instance)))

    def test_nodes_in_instance_set(self):
        content_geo = _make_geo("content_GRP", "cube")
        proxy_geo = _make_geo("proxy_GRP", "cube")
        instance_set = cmds.sets(content_geo, name="assMain")
        proxy_set = cmds.sets(proxy_geo, name="assMain_proxy_SET")
        cmds.sets(proxy_set, forceElement=instance_set)

        instance = self._collect(instance_set)

        self.assertEqual(
            sorted(instance.data["members"]), _hierarchy(content_geo))
        self.assertEqual(
            sorted(instance.data["proxy"]), _hierarchy(proxy_geo))


def run():
    """Run the tests and return whether they all passed."""
    if not IS_STANDALONE and cmds.file(query=True, modified=True):
        raise RuntimeError(
            "Current scene has unsaved changes. Save or discard them "
            "before running these tests, since each test creates a new "
            "scene.")
    print("Maya {}, testing: {}".format(
        cmds.about(version=True), collect_arnold_scene_source.__file__))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        TestCollectArnoldSceneSource)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(
        suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run()
    if IS_STANDALONE:
        maya.standalone.uninitialize()
        sys.exit(0 if success else 1)
