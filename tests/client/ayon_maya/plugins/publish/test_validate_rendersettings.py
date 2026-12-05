"""Tests for the `Validate Render Settings` repair of the image prefix.

The repair must set the image prefix from the render settings, like the
AYON > Set Workfile Attributes > Render Settings menu action does, and the
repaired scene must pass the validation.
See: https://github.com/ynput/ayon-maya/issues/353

WARNING: Each test creates a new scene (forcefully), discarding the current
scene. When run in an interactive Maya session with unsaved changes the tests
refuse to run.

Run with `mayapy` of the Maya version you want to test (no AYON needed):

    mayapy tests/client/ayon_maya/plugins/publish/test_validate_rendersettings.py

The Arnold tests are skipped when MtoA cannot be loaded.

"""
import os
import sys
import types
import logging
import unittest
import contextlib
import importlib.util
from unittest import mock

import maya.standalone
from maya import cmds, mel

IS_STANDALONE = not hasattr(cmds, "about")
if IS_STANDALONE:
    maya.standalone.initialize()


REPO_ROOT = os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "..", ".."))
CLIENT_DIR = os.path.join(REPO_ROOT, "client", "ayon_maya")

CUSTOM_PREFIX = "<Scene>/<RenderLayer>/<Camera>/<RenderLayer>"
TASK_ENTITY = {"attrib": {
    "resolutionWidth": 1920, "resolutionHeight": 1080, "pixelAspect": 1.0}}


def _get_stub_modules():
    """Return minimal stand-ins for the modules the plug-in imports.

    These are only used when `ayon_maya` is not importable, since those
    modules require a full AYON environment.
    """
    class Plugin:
        log = logging.getLogger("test_validate_rendersettings")

    class OptionalPyblishPluginMixin:
        def is_active(self, data):
            return True

    def set_attribute(attribute, value, node):
        cmds.setAttr("{}.{}".format(node, attribute), value)

    modules = {
        "ayon_core": {},
        "ayon_core.lib": {"Logger": types.SimpleNamespace(
            get_logger=logging.getLogger)},
        "ayon_core.settings": {"get_project_settings": None},
        "ayon_core.pipeline": {
            "CreatorError": RuntimeError,
            "get_current_project_name": None,
        },
        "ayon_core.pipeline.context_tools": {
            "get_current_task_entity": None},
        "ayon_core.pipeline.publish": {
            "OptionalPyblishPluginMixin": OptionalPyblishPluginMixin,
            "PublishValidationError": RuntimeError,
            "RepairAction": object,
            "ValidateContentsOrder": 0,
        },
        "ayon_maya": {},
        "ayon_maya.api": {},
        "ayon_maya.api.lib": {
            "get_attr_in_layer": lambda attr, layer: cmds.getAttr(attr),
            "renderlayer": lambda layer: contextlib.nullcontext(),
            "reset_frame_range": lambda **kwargs: None,
            "set_attribute": set_attribute,
        },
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


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_modules():
    """Return `lib_rendersettings` and the validator plug-in module."""
    try:
        from ayon_maya.api import lib_rendersettings
        stubs = {}
    except ImportError:
        stubs = _get_stub_modules()

    originals = {name: sys.modules.get(name) for name in stubs}
    sys.modules.update(stubs)
    try:
        if stubs:
            name = "ayon_maya.api.lib_rendersettings"
            originals[name] = sys.modules.get(name)
            lib_rendersettings = _load(
                name,
                os.path.join(CLIENT_DIR, "api", "lib_rendersettings.py"))
            stubs["ayon_maya.api"].lib_rendersettings = lib_rendersettings
            sys.modules[name] = lib_rendersettings
        validator = _load(
            "_test_validate_rendersettings",
            os.path.join(CLIENT_DIR, "plugins", "publish",
                         "validate_rendersettings.py"))
    finally:
        for name, original in originals.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original
    return lib_rendersettings, validator


lib_rendersettings, validate_rendersettings = _load_modules()
ValidateRenderSettings = validate_rendersettings.ValidateRenderSettings
RenderSettings = lib_rendersettings.RenderSettings


def _has_arnold():
    try:
        cmds.loadPlugin("mtoa", quiet=True)
    except RuntimeError:
        return False
    return True


requires_arnold = unittest.skipUnless(_has_arnold(), "MtoA not available")


def _get_project_settings(renderer, image_prefix):
    render_settings = {
        "aov_separator": "underscore",
        "reset_current_frame": False,
        "remove_aovs": False,
        "enable_all_lights": True,
        "arnold_renderer": {
            "image_prefix": "<Scene>/<RenderLayer>/<RenderLayer>",
            "image_format": "exr",
            "multilayer_exr": True,
            "tiled": True,
            "aov_list": [],
            "additional_options": [],
        },
        "vray_renderer": {"image_prefix": "<scene>/<Layer>/<Layer>"},
        "redshift_renderer": {
            "image_prefix": "<Scene>/<RenderLayer>/<RenderLayer>"},
        "renderman_renderer": {
            "image_prefix": "<layer>{aov_separator}<aov>.<f4>.<ext>",
            "image_dir": "<scene>/<layer>",
            "imageDisplay_dir": "",
            "cryptomatte_dir": "",
            "watermark_dir": "",
        },
        "mayahardware2_renderer": {
            "image_prefix": "<Scene>/<RenderLayer>/<RenderLayer>"},
    }
    render_settings["{}_renderer".format(renderer)]["image_prefix"] = (
        image_prefix)
    return {"maya": {
        "render_settings": render_settings,
        "publish": {"ValidateRenderSettings": {}},
    }}


def _make_instance(renderer, image_prefix):
    context = types.SimpleNamespace(data={
        "project_settings": _get_project_settings(renderer, image_prefix)})
    return types.SimpleNamespace(context=context, data={
        "renderer": renderer,
        "renderlayer": "defaultRenderLayer",
        "setMembers": "defaultRenderLayer",
        "aovSeparator": "_",
        "cameras": [],
        "renderSetupIncludeLights": True,
    })


class TestRepairImagePrefix(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not IS_STANDALONE and cmds.file(query=True, modified=True):
            raise RuntimeError(
                "Current scene has unsaved changes. Save or discard them "
                "before running these tests, as they create new scenes.")

    def setUp(self):
        cmds.file(new=True, force=True)
        patcher = mock.patch.object(
            lib_rendersettings, "get_current_task_entity",
            lambda fields=None: TASK_ENTITY)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        cmds.file(new=True, force=True)

    def repair(self, renderer, image_prefix):
        """Repair and return the image prefix, asserting it validates."""
        instance = _make_instance(renderer, image_prefix)
        ValidateRenderSettings.repair(instance)
        self.assertFalse(ValidateRenderSettings.get_invalid(instance))
        return cmds.getAttr(RenderSettings.get_image_prefix_attr(renderer))

    def apply_menu(self, renderer, image_prefix):
        """Apply the render settings like the menu action, return prefix."""
        cmds.setAttr("defaultRenderGlobals.currentRenderer", renderer,
                     type="string")
        RenderSettings(
            _get_project_settings(renderer, image_prefix)
        ).set_default_renderer_settings(renderer)
        return cmds.getAttr(RenderSettings.get_image_prefix_attr(renderer))

    def test_mayahardware2_repair_matches_menu(self):
        self.assertEqual(
            self.repair("mayahardware2", CUSTOM_PREFIX), CUSTOM_PREFIX)
        self.assertEqual(
            self.apply_menu("mayahardware2", CUSTOM_PREFIX), CUSTOM_PREFIX)

    @requires_arnold
    def test_arnold_merged_aovs_repair_matches_menu(self):
        mel.eval("source unifiedRenderGlobalsWindow")
        self.assertEqual(
            self.apply_menu("arnold", CUSTOM_PREFIX), CUSTOM_PREFIX)
        self.assertTrue(cmds.getAttr("defaultArnoldDriver.mergeAOVs"))
        cmds.setAttr("defaultRenderGlobals.imageFilePrefix", "",
                     type="string")
        self.assertEqual(self.repair("arnold", CUSTOM_PREFIX), CUSTOM_PREFIX)

    @requires_arnold
    def test_arnold_merged_aovs_removes_aov_token(self):
        from mtoa.core import createOptions
        createOptions()
        cmds.setAttr("defaultArnoldDriver.mergeAOVs", True)
        self.assertEqual(
            self.repair("arnold",
                        CUSTOM_PREFIX + "{aov_separator}<RenderPass>"),
            CUSTOM_PREFIX)

    @requires_arnold
    def test_arnold_separate_aovs_adds_aov_token(self):
        from mtoa.core import createOptions
        createOptions()
        cmds.setAttr("defaultArnoldDriver.mergeAOVs", False)
        self.assertEqual(
            self.repair("arnold", CUSTOM_PREFIX),
            CUSTOM_PREFIX + "_<RenderPass>")


def run():
    """Run the tests and return whether they all passed."""
    print("Maya {}, testing: {}".format(
        cmds.about(version=True), validate_rendersettings.__file__))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        TestRepairImagePrefix)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(
        suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run()
    if IS_STANDALONE:
        maya.standalone.uninitialize()
        sys.exit(0 if success else 1)
