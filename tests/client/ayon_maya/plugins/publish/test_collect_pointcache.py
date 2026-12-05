"""Tests for `Collect Pointcache`.

The `proxy_SET` is not content to publish, so it must never count as a member
of the pointcache instance. Otherwise an empty pointcache passes the
"Instance has members" validation and fails or publishes nothing later.

WARNING: Each test creates a new scene (forcefully), discarding the current
scene. When run in an interactive Maya session with unsaved changes the tests
refuse to run.

Run with `mayapy` of the Maya version you want to test (no AYON needed):

    mayapy tests/client/ayon_maya/plugins/publish/test_collect_pointcache.py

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
CLIENT_DIR = os.path.join(REPO_ROOT, "client", "ayon_maya")


def _get_stub_modules():
    """Return minimal stand-ins for the modules the collector imports.

    These are only used when `ayon_maya` is not importable, since those
    modules require a full AYON environment.
    """
    class MayaInstancePlugin:
        log = logging.getLogger("test_collect_pointcache")

    modules = {
        "pyblish": {},
        "pyblish.api": {"CollectorOrder": 0},
        "ayon_maya": {},
        "ayon_maya.api": {},
        "ayon_maya.api.plugin": {"MayaInstancePlugin": MayaInstancePlugin},
    }
    stubs = {}
    for name, attrs in modules.items():
        module = types.ModuleType(name)
        module.__path__ = []
        module.__dict__.update(attrs)
        stubs[name] = module
    stubs["pyblish"].api = stubs["pyblish.api"]
    stubs["ayon_maya.api"].plugin = stubs["ayon_maya.api.plugin"]
    return stubs


def _load_collector():
    try:
        import pyblish.api  # noqa: F401
        import ayon_maya.api.plugin  # noqa: F401
        stubs = {}
    except ImportError:
        stubs = _get_stub_modules()
    path = os.path.join(CLIENT_DIR, "plugins", "publish",
                        "collect_pointcache.py")
    spec = importlib.util.spec_from_file_location(
        "_test_collect_pointcache", path)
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


collect_pointcache = _load_collector()


class FakeInstance(list):
    def __init__(self, members):
        super().__init__(members)
        self.data = {"setMembers": list(members)}


class TestCollectPointcacheProxySet(unittest.TestCase):

    def setUp(self):
        cmds.file(new=True, force=True)
        self.proxy_set = cmds.sets(empty=True, name="pointcacheMain_proxy_SET")

    def collect(self, members):
        instance = FakeInstance(members)
        collect_pointcache.CollectPointcache().process(instance)
        return instance

    def test_empty_proxy_set_is_not_a_member(self):
        instance = self.collect([self.proxy_set])

        self.assertEqual(instance.data["setMembers"], [])
        self.assertEqual(list(instance), [])
        self.assertNotIn("proxy", instance.data)

    def test_filled_proxy_set_is_not_a_member(self):
        cube = cmds.polyCube(name="proxy_GEO")[0]
        cmds.sets(cube, addElement=self.proxy_set)
        mesh = cmds.polyCube(name="body_GEO")[0]

        instance = self.collect([mesh, self.proxy_set])

        self.assertEqual(instance.data["setMembers"], [mesh])
        self.assertEqual(list(instance), [mesh])
        self.assertEqual(instance.data["proxyRoots"], ["|proxy_GEO"])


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
