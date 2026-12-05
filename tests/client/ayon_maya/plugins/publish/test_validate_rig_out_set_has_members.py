"""Tests for `Validate Rig Out Set Has Members`.

WARNING: Each test creates a new scene (forcefully), discarding the current
scene. When run in an interactive Maya session with unsaved changes the tests
refuse to run.

Run with `mayapy` of the Maya version you want to test (no AYON needed):

    mayapy tests/client/ayon_maya/plugins/publish/test_validate_rig_out_set_has_members.py

"""
import os
import sys
import types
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


class PublishValidationError(Exception):
    def __init__(self, message, title=None, **kwargs):
        super().__init__(message)
        self.title = title


def _get_stub_modules():
    """Return minimal stand-ins for the modules the validator imports.

    These are only used when `ayon_maya` is not importable, since those
    modules require a full AYON environment.
    """
    class OptionalPyblishPluginMixin:
        def is_active(self, data):
            return True

    class MayaInstancePlugin:
        pass

    modules = {
        "ayon_core": {},
        "ayon_core.pipeline": {},
        "ayon_core.pipeline.publish": {
            "OptionalPyblishPluginMixin": OptionalPyblishPluginMixin,
            "PublishValidationError": PublishValidationError,
            "ValidateContentsOrder": 1,
        },
        "ayon_maya": {},
        "ayon_maya.api": {},
        "ayon_maya.api.action": {"SelectInvalidAction": object},
        "ayon_maya.api.plugin": {"MayaInstancePlugin": MayaInstancePlugin},
    }
    stubs = {}
    for name, attrs in modules.items():
        module = types.ModuleType(name)
        module.__path__ = []
        module.__dict__.update(attrs)
        stubs[name] = module
    stubs["ayon_maya"].api = stubs["ayon_maya.api"]
    stubs["ayon_maya.api"].action = stubs["ayon_maya.api.action"]
    stubs["ayon_maya.api"].plugin = stubs["ayon_maya.api.plugin"]
    return stubs


def _load_validator():
    global PublishValidationError
    try:
        import ayon_maya.api.plugin  # noqa: F401
        from ayon_core.pipeline.publish import PublishValidationError
        stubs = {}
    except ImportError:
        stubs = _get_stub_modules()
    path = os.path.join(CLIENT_DIR, "plugins", "publish",
                        "validate_rig_out_set_has_members.py")
    spec = importlib.util.spec_from_file_location(
        "_test_validate_rig_out_set_has_members", path)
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


validate_rig_out_set_has_members = _load_validator()
Validator = validate_rig_out_set_has_members.ValidateRigOutSetHasMembers


class FakeInstance:
    def __init__(self, rig_sets):
        self.data = {"rig_sets": rig_sets}


class TestValidateRigOutSetHasMembers(unittest.TestCase):

    def setUp(self):
        cmds.file(new=True, force=True)
        self.out_set = cmds.sets(empty=True, name="rigMain_out_SET")
        self.skeleton_set = cmds.sets(
            empty=True, name="rigMain_skeletonAnim_SET")
        self.instance = FakeInstance({
            "out_SET": self.out_set,
            "skeletonAnim_SET": self.skeleton_set,
        })

    def test_empty_out_set_is_invalid(self):
        self.assertEqual(Validator.get_invalid(self.instance), [self.out_set])
        with self.assertRaises(PublishValidationError):
            Validator().process(self.instance)

    def test_out_set_with_members_is_valid(self):
        cmds.sets(cmds.polyCube()[0], addElement=self.out_set)
        self.assertEqual(Validator.get_invalid(self.instance), [])
        Validator().process(self.instance)

    def test_empty_out_set_with_skeleton_is_valid(self):
        cmds.select(clear=True)
        cmds.sets(cmds.joint(), addElement=self.skeleton_set)
        self.assertEqual(Validator.get_invalid(self.instance), [])

    def test_missing_out_set_is_skipped(self):
        self.assertEqual(Validator.get_invalid(FakeInstance({})), [])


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
