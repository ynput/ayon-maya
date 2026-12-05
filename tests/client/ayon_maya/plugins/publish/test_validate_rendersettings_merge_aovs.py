"""Tests for `Validate Render Settings` with Arnold Merge AOVs per layer.

The validation of a render layer must use that layer's Merge AOVs value,
not the value of the render layer that is currently visible.

WARNING: Each test creates a new scene (forcefully), discarding the current
scene. When run in an interactive Maya session with unsaved changes the tests
refuse to run.

Run with `mayapy` of the Maya version you want to test (no AYON needed):

    mayapy tests/client/ayon_maya/plugins/publish/test_validate_rendersettings_merge_aovs.py

The tests are skipped when MtoA cannot be loaded.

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

from maya.app.renderSetup.model import renderSetup  # noqa: E402


REPO_ROOT = os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "..", ".."))
VALIDATOR_PATH = os.path.join(
    REPO_ROOT, "client", "ayon_maya", "plugins", "publish",
    "validate_rendersettings.py")

PREFIX_MERGED = "<Scene>/<RenderLayer>/<RenderLayer>"
PREFIX_SEPARATE = "<Scene>/<RenderLayer>/<RenderLayer>_<RenderPass>"


def _get_attr_in_layer(attr, layer, as_string=True):
    """Return the attribute value Maya evaluates in the render layer."""
    rs = renderSetup.instance()
    visible = rs.getVisibleRenderLayer()
    if layer == "defaultRenderLayer":
        rs.switchToLayer(rs.getDefaultRenderLayer())
    else:
        rs.switchToLayer(rs.getRenderLayer(layer))
    try:
        return cmds.getAttr(attr, asString=as_string)
    finally:
        rs.switchToLayer(visible)


def _get_stub_modules():
    """Return minimal stand-ins for the modules the plug-in imports.

    These are only used when `ayon_maya` is not importable, since those
    modules require a full AYON environment.
    """
    class Plugin:
        log = logging.getLogger("test_validate_rendersettings_merge_aovs")

    class RenderSettings:
        @staticmethod
        def get_padding_attr(renderer):
            return "defaultRenderGlobals.extensionPadding"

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
        "ayon_maya.api.lib": {"get_attr_in_layer": _get_attr_in_layer},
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
            "_test_validate_rendersettings_merge_aovs", VALIDATOR_PATH)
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


@unittest.skipUnless(_has_arnold(), "MtoA not available")
class TestMergeAOVsPerLayer(unittest.TestCase):
    """Layer `merged` overrides Merge AOVs on and uses a prefix without
    `<RenderPass>`, layer `separate` keeps Merge AOVs off and a prefix with
    `<RenderPass>`. Both are valid, whichever layer is visible."""

    @classmethod
    def setUpClass(cls):
        if not IS_STANDALONE and cmds.file(query=True, modified=True):
            raise RuntimeError(
                "Current scene has unsaved changes. Save or discard them "
                "before running these tests, as they create new scenes.")

    def setUp(self):
        from mtoa.core import createOptions

        cmds.file(new=True, force=True)
        self.rs = renderSetup.instance()
        self.rs.clearAll()
        cmds.setAttr("defaultRenderGlobals.currentRenderer", "arnold",
                     type="string")
        createOptions()
        cmds.setAttr("defaultRenderGlobals.animation", True)
        cmds.setAttr("defaultRenderGlobals.extensionPadding", 4)
        cmds.setAttr("defaultArnoldDriver.mergeAOVs", False)
        cmds.setAttr("defaultRenderGlobals.imageFilePrefix",
                     PREFIX_SEPARATE, type="string")

        merged = self.rs.createRenderLayer("merged")
        collection = merged.renderSettingsCollectionInstance()
        for node, attr, value in [
            ("defaultArnoldDriver", "mergeAOVs", True),
            ("defaultRenderGlobals", "imageFilePrefix", PREFIX_MERGED),
        ]:
            collection.createAbsoluteOverride(node, attr).setAttrValue(value)
        self.rs.createRenderLayer("separate")

    def tearDown(self):
        renderSetup.instance().clearAll()
        cmds.file(new=True, force=True)

    def get_invalid(self, layer):
        context = types.SimpleNamespace(data={"project_settings": {"maya": {
            "render_settings": {
                "aov_separator": "underscore",
                "enable_all_lights": True,
            },
            "publish": {"ValidateRenderSettings": {}},
        }}})
        instance = types.SimpleNamespace(context=context, data={
            "renderer": "arnold",
            "renderlayer": layer,
            "aovSeparator": "_",
            "cameras": [],
            "renderSetupIncludeLights": True,
        })
        return ValidateRenderSettings.get_invalid(instance)

    def assert_valid(self, layer, visible):
        self.rs.switchToLayer(self.rs.getRenderLayer(visible))
        self.assertFalse(
            self.get_invalid(layer),
            "Layer '{}' is invalid while '{}' is visible".format(
                layer, visible))

    def test_merged_layer_valid_while_other_layer_visible(self):
        self.assert_valid("merged", visible="separate")

    def test_merged_layer_valid_while_default_layer_visible(self):
        self.rs.switchToLayer(self.rs.getDefaultRenderLayer())
        self.assertFalse(self.get_invalid("merged"))

    def test_separate_layer_valid_while_merged_layer_visible(self):
        self.assert_valid("separate", visible="merged")

    def test_merged_layer_valid_while_visible(self):
        self.assert_valid("merged", visible="merged")


def run():
    """Run the tests and return whether they all passed."""
    print("Maya {}, testing: {}".format(
        cmds.about(version=True), validate_rendersettings.__file__))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        TestMergeAOVsPerLayer)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(
        suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run()
    if IS_STANDALONE:
        maya.standalone.uninitialize()
        sys.exit(0 if success else 1)
