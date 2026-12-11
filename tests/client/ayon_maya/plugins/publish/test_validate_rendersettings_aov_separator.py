"""Tests for `Validate Render Settings` AOV separator from the settings.

The collected `aovSeparator` is parsed from the scene's own image prefix, so
the validation and its repair must use the AOV separator from the render
settings (`maya/render_settings/aov_separator`) to compare the scene with.

WARNING: Each test creates a new scene (forcefully), discarding the current
scene. When run in an interactive Maya session with unsaved changes the tests
refuse to run.

Run with `mayapy` of the Maya version you want to test (no AYON needed):

    mayapy tests/client/ayon_maya/plugins/publish/test_validate_rendersettings_aov_separator.py

The tests are skipped when MtoA cannot be loaded.

"""
import os
import sys
import types
import logging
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
VALIDATOR_PATH = os.path.join(
    REPO_ROOT, "client", "ayon_maya", "plugins", "publish",
    "validate_rendersettings.py")

PREFIX_UNDERSCORE = "<Scene>/<RenderLayer>/<RenderLayer>_<RenderPass>"
PREFIX_DOT = "<Scene>/<RenderLayer>/<RenderLayer>.<RenderPass>"


def _get_stub_modules():
    """Return minimal stand-ins for the modules the plug-in imports.

    These are only used when `ayon_maya` is not importable, since those
    modules require a full AYON environment.
    """
    class Plugin:
        log = logging.getLogger("test_validate_rendersettings_aov_separator")

    class RenderSettings:
        @staticmethod
        def get_padding_attr(renderer):
            return "defaultRenderGlobals.extensionPadding"

        @staticmethod
        def get_image_prefix_attr(renderer):
            return "defaultRenderGlobals.imageFilePrefix"

    modules = {
        "ayon_core": {},
        "ayon_core.pipeline": {},
        "ayon_core.pipeline.publish": {
            "OptionalPyblishPluginMixin": object,
            "PublishValidationError": RuntimeError,
            "RepairAction": object,
            "ValidateContentsOrder": 0,
        },
        "ayon_maya": {},
        "ayon_maya.api": {},
        "ayon_maya.api.lib": {
            "get_attr_in_layer": (
                lambda attr, layer, as_string=True: cmds.getAttr(attr)),
            "renderlayer": lambda layer: contextlib.nullcontext(),
        },
        "ayon_maya.api.lib_rendersettings": {
            "RenderSettings": RenderSettings},
        "ayon_maya.api.plugin": {"MayaInstancePlugin": Plugin},
    }
    stubs = {}
    for name, attrs in modules.items():
        stub = types.ModuleType(name)
        stub.__path__ = []
        stub.__dict__.update(attrs)
        stubs[name] = stub
        parent, _, child = name.rpartition(".")
        if parent:
            setattr(stubs[parent], child, stub)
    return stubs


def _load_validator():
    """Return the validator plug-in module from this repository."""
    try:
        from ayon_maya.api import lib  # noqa: F401
        stubs = {}
    except ImportError:
        stubs = _get_stub_modules()

    originals = {name: sys.modules.get(name) for name in stubs}
    sys.modules.update(stubs)
    try:
        spec = importlib.util.spec_from_file_location(
            "_test_validate_rendersettings_aov_separator", VALIDATOR_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        for name, original in originals.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original
    return module


validate_rendersettings = _load_validator()
ValidateRenderSettings = validate_rendersettings.ValidateRenderSettings


def _has_arnold():
    try:
        cmds.loadPlugin("mtoa", quiet=True)
    except RuntimeError:
        return False
    return True


def _make_instance(settings_separator, scene_separator):
    context = types.SimpleNamespace(data={"project_settings": {"maya": {
        "render_settings": {
            "aov_separator": settings_separator,
            "enable_all_lights": True,
            "arnold_renderer": {
                "image_prefix": (
                    "<Scene>/<RenderLayer>/<RenderLayer>"
                    "{aov_separator}<RenderPass>"
                ),
            },
        },
        "publish": {"ValidateRenderSettings": {}},
    }}})
    return types.SimpleNamespace(context=context, data={
        "renderer": "arnold",
        "renderlayer": "defaultRenderLayer",
        "setMembers": "defaultRenderLayer",
        # Collected from the scene's image prefix
        "aovSeparator": scene_separator,
        "cameras": [],
        "renderSetupIncludeLights": True,
    })


@unittest.skipUnless(_has_arnold(), "MtoA not available")
class TestAOVSeparatorFromSettings(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not IS_STANDALONE and cmds.file(query=True, modified=True):
            raise RuntimeError(
                "Current scene has unsaved changes. Save or discard them "
                "before running these tests, as they create new scenes.")

    def setUp(self):
        from mtoa.core import createOptions

        cmds.file(new=True, force=True)
        cmds.setAttr("defaultRenderGlobals.currentRenderer", "arnold",
                     type="string")
        createOptions()
        cmds.setAttr("defaultRenderGlobals.animation", True)
        cmds.setAttr("defaultRenderGlobals.extensionPadding", 4)
        cmds.setAttr("defaultArnoldDriver.mergeAOVs", False)
        cmds.setAttr("defaultRenderGlobals.imageFilePrefix",
                     PREFIX_UNDERSCORE, type="string")

    def tearDown(self):
        cmds.file(new=True, force=True)

    def get_warnings(self, instance):
        with self.assertLogs(ValidateRenderSettings.log, "WARNING") as logs:
            ValidateRenderSettings.log.warning("start")
            ValidateRenderSettings.get_invalid(instance)
        return [line for line in logs.output if "prefix differs" in line]

    def test_prefix_with_other_separator_warns(self):
        instance = _make_instance("dot", scene_separator="_")
        warnings = self.get_warnings(instance)
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn(PREFIX_DOT, warnings[0])

    def test_prefix_with_settings_separator_does_not_warn(self):
        instance = _make_instance("underscore", scene_separator="_")
        self.assertEqual(self.get_warnings(instance), [])

    def test_repair_uses_settings_separator(self):
        instance = _make_instance("dot", scene_separator="_")
        ValidateRenderSettings.repair(instance)
        self.assertEqual(
            cmds.getAttr("defaultRenderGlobals.imageFilePrefix"), PREFIX_DOT)
        self.assertEqual(self.get_warnings(instance), [])


def run():
    """Run the tests and return whether they all passed."""
    print("Maya {}, testing: {}".format(
        cmds.about(version=True), validate_rendersettings.__file__))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        TestAOVSeparatorFromSettings)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(
        suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run()
    if IS_STANDALONE:
        maya.standalone.uninitialize()
        sys.exit(0 if success else 1)
