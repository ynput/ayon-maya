"""Tests for the Arnold image prefix set by `RenderSettings`.

`RenderSettings.set_default_renderer_settings` is what the
AYON > Set Workfile Attributes > Render Settings menu action and the render
creator run.

WARNING: Each test creates a new scene (forcefully), discarding the current
scene. When run in an interactive Maya session with unsaved changes the tests
refuse to run.

Run with `mayapy` of a Maya version with MtoA (no AYON needed):

    mayapy tests/client/ayon_maya/api/test_lib_rendersettings.py

The tests are skipped when MtoA cannot be loaded.

"""
import os
import sys
import types
import logging
import unittest
import importlib.util
from unittest import mock

import maya.standalone
from maya import cmds, mel

IS_STANDALONE = not hasattr(cmds, "about")
if IS_STANDALONE:
    maya.standalone.initialize()


REPO_ROOT = os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", ".."))
LIB_PATH = os.path.join(
    REPO_ROOT, "client", "ayon_maya", "api", "lib_rendersettings.py")

TASK_ENTITY = {"attrib": {
    "resolutionWidth": 1920, "resolutionHeight": 1080, "pixelAspect": 1.0}}


def _load_lib_rendersettings():
    """Return `lib_rendersettings`, with stubs when AYON is not available."""
    try:
        from ayon_maya.api import lib_rendersettings
        return lib_rendersettings
    except ImportError:
        pass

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
        "ayon_maya": {},
        "ayon_maya.api": {},
        "ayon_maya.api.lib": {"reset_frame_range": lambda **kwargs: None},
    }
    originals = {name: sys.modules.get(name) for name in modules}
    for name, attrs in modules.items():
        stub = types.ModuleType(name)
        stub.__dict__.update(attrs)
        sys.modules[name] = stub
    try:
        spec = importlib.util.spec_from_file_location(
            "_test_lib_rendersettings", LIB_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        for name, original in originals.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original
    return module


lib_rendersettings = _load_lib_rendersettings()
RenderSettings = lib_rendersettings.RenderSettings


def _has_arnold():
    try:
        cmds.loadPlugin("mtoa", quiet=True)
    except RuntimeError:
        return False
    return True


def _get_project_settings(image_prefix, multilayer_exr):
    render_settings = {
        "aov_separator": "dot",
        "reset_current_frame": False,
        "remove_aovs": False,
        "arnold_renderer": {
            "image_prefix": image_prefix,
            "image_format": "exr",
            "multilayer_exr": multilayer_exr,
            "tiled": True,
            "aov_list": ["N"],
            "additional_options": [],
        },
        "vray_renderer": {"image_prefix": ""},
        "redshift_renderer": {"image_prefix": ""},
        "renderman_renderer": {
            "image_prefix": "",
            "image_dir": "",
            "imageDisplay_dir": "",
            "cryptomatte_dir": "",
            "watermark_dir": "",
        },
        "mayahardware2_renderer": {"image_prefix": ""},
    }
    return {"maya": {"render_settings": render_settings}}


@unittest.skipUnless(_has_arnold(), "MtoA not available")
class TestArnoldImagePrefix(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not IS_STANDALONE and cmds.file(query=True, modified=True):
            raise RuntimeError(
                "Current scene has unsaved changes. Save or discard them "
                "before running these tests, as they create new scenes.")

    def setUp(self):
        cmds.file(new=True, force=True)
        mel.eval("source unifiedRenderGlobalsWindow")
        cmds.setAttr("defaultRenderGlobals.currentRenderer", "arnold",
                     type="string")
        patcher = mock.patch.object(
            lib_rendersettings, "get_current_task_entity",
            lambda fields=None: TASK_ENTITY)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        cmds.file(new=True, force=True)

    def apply(self, image_prefix, multilayer_exr):
        """Apply the render settings like the menu action, return prefix."""
        RenderSettings(
            _get_project_settings(image_prefix, multilayer_exr)
        ).set_default_renderer_settings("arnold")
        self.assertEqual(
            cmds.getAttr("defaultArnoldDriver.mergeAOVs"), multilayer_exr)
        return cmds.getAttr("defaultRenderGlobals.imageFilePrefix")

    def test_aov_separator_is_replaced(self):
        prefix = self.apply(
            "<Scene>/<RenderLayer>/<RenderLayer>{aov_separator}<RenderPass>",
            multilayer_exr=False)
        self.assertEqual(
            prefix, "<Scene>/<RenderLayer>/<RenderLayer>.<RenderPass>")

    def test_merged_aovs_keep_default_prefix(self):
        prefix = self.apply(
            "<Scene>/<RenderLayer>/<RenderLayer>", multilayer_exr=True)
        self.assertEqual(prefix, "<Scene>/<RenderLayer>/<RenderLayer>")

    def test_merged_aovs_remove_aov_token(self):
        for image_prefix in [
            "<Scene>/<RenderLayer>/<RenderLayer>{aov_separator}<RenderPass>",
            "<RenderPass>/<Scene>/<RenderLayer>/<RenderLayer>",
            "<Scene>/<RenderLayer>/<RenderPass>/<RenderLayer>",
        ]:
            with self.subTest(image_prefix=image_prefix):
                prefix = self.apply(image_prefix, multilayer_exr=True)
                self.assertEqual(
                    prefix, "<Scene>/<RenderLayer>/<RenderLayer>")

    def test_separate_aovs_add_aov_token(self):
        prefix = self.apply(
            "<Scene>/<RenderLayer>/<RenderLayer>", multilayer_exr=False)
        self.assertEqual(
            prefix, "<Scene>/<RenderLayer>/<RenderLayer>.<RenderPass>")


def run():
    """Run the tests and return whether they all passed."""
    print("Maya {}, testing: {}".format(
        cmds.about(version=True), lib_rendersettings.__file__))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        TestArnoldImagePrefix)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(
        suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run()
    if IS_STANDALONE:
        maya.standalone.uninitialize()
        sys.exit(0 if success else 1)
