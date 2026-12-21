"""Tests for `Collect Review` with a review nested in another product.

A review nested in another product (e.g. a model or camera) passes its data
to that product. The list of review cameras must not end up in the `cameras`
key, which the FBX extraction reads as its boolean "export cameras" option.
See: https://github.com/ynput/ayon-maya/issues/230

WARNING: Each test creates a new scene (forcefully), discarding the current
scene. When run in an interactive Maya session with unsaved changes the tests
refuse to run.

Run with `mayapy` of the Maya version you want to test (no AYON needed):

    mayapy tests/client/ayon_maya/plugins/publish/test_collect_review.py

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


class _ListHandler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.messages = []

    def emit(self, record):
        self.messages.append(record.getMessage())


def _get_stub_modules():
    """Return minimal stand-ins for the modules the plug-ins import.

    These are only used when `ayon_maya` is not importable, since those
    modules require a full AYON environment.
    """
    class Plugin:
        log = logging.getLogger("test_collect_review")

    class PublishError(Exception):
        def __init__(self, message, title=None):
            super().__init__(message)

    def get_attribute_input(attr):
        return None

    def maintained_selection():
        raise NotImplementedError

    modules = {
        "ayon_api": {},
        "pyblish": {},
        "pyblish.api": {"CollectorOrder": 0},
        "ayon_core": {},
        "ayon_core.pipeline": {"KnownPublishError": PublishError},
        "ayon_core.pipeline.publish": {
            "ValidateContentsOrder": 1,
            "PublishValidationError": PublishError,
        },
        "ayon_maya": {},
        "ayon_maya.api": {},
        "ayon_maya.api.lib": {
            "get_attribute_input": get_attribute_input,
            "maintained_selection": maintained_selection,
        },
        "ayon_maya.api.plugin": {
            "MayaInstancePlugin": Plugin,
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
    stubs["pyblish"].api = stubs["pyblish.api"]
    return stubs


def _load_module(relative_path, stubs):
    path = os.path.join(CLIENT_DIR, *relative_path.split("/"))
    name = "_test_" + os.path.splitext(os.path.basename(path))[0]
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


def _load_modules():
    """Return the `collect_review`, `validate_review` and `fbx` modules."""
    try:
        import ayon_maya.api.fbx  # noqa: F401
        stubs = {}
    except ImportError:
        stubs = _get_stub_modules()
    return (
        _load_module("plugins/publish/collect_review.py", stubs),
        _load_module("plugins/publish/validate_review.py", stubs),
        _load_module("api/fbx.py", stubs),
    )


collect_review, validate_review, fbx = _load_modules()


class FakeContext(list):
    def __init__(self):
        super().__init__()
        self.data = {"fps": 25.0}


class FakeInstance:
    def __init__(self, context, name, data):
        self.context = context
        self.name = name
        self.data = data
        context.append(self)


class TestCollectReviewNested(unittest.TestCase):

    def setUp(self):
        cmds.file(new=True, force=True)
        cmds.loadPlugin("fbxmaya", quiet=True)
        self.camera = cmds.camera(name="reviewCam")[0]
        self.camera_shape = cmds.ls(
            cmds.listRelatives(self.camera, shapes=True, fullPath=True),
            long=True)[0]
        self.context = FakeContext()

    def _add_review_instance(self, parent_node):
        review_set = cmds.sets(
            [parent_node, self.camera], name="reviewMain")
        data = {
            "instance_node": review_set,
            "setMembers": cmds.ls(
                cmds.sets(review_set, query=True), long=True),
            "frameStart": 1001,
            "frameEnd": 1010,
            "handleStart": 0,
            "handleEnd": 0,
            "frameStartHandle": 1001,
            "frameEndHandle": 1010,
            "step": 1,
            "review_width": 0,
            "review_height": 0,
            "isolate": False,
            "transparency": "preset",
            "publish_attributes": {},
        }
        return FakeInstance(self.context, review_set, data)

    def _collect_review(self, review_instance):
        plugin = collect_review.CollectReview()
        playblast = cmds.playblast
        cmds.playblast = lambda **kwargs: "modelPanel4"
        try:
            plugin.process(review_instance)
        finally:
            cmds.playblast = playblast

    def _fbx_overrides(self, instance):
        extractor = fbx.FBXExtractor(log=logging.getLogger("test_fbx"))
        handler = _ListHandler()
        extractor.log.addHandler(handler)
        try:
            options = extractor.parse_overrides(
                instance, extractor.default_options)
        finally:
            extractor.log.removeHandler(handler)
        return options, handler.messages

    def test_camera_product_keeps_fbx_cameras_option(self):
        camera_set = cmds.sets(self.camera, name="cameraMain")
        camera_instance = FakeInstance(self.context, camera_set, {
            "instance_node": camera_set,
            "families": ["fbx"],
            # Set by `Collect Camera for FBX export`
            "cameras": True,
            "publish_attributes": {},
        })
        review_instance = self._add_review_instance(camera_set)

        self._collect_review(review_instance)

        options, warnings = self._fbx_overrides(camera_instance)
        self.assertEqual(warnings, [])
        self.assertIs(options["cameras"], True)
        self.assertEqual(
            camera_instance.data["review_cameras"], [self.camera_shape])
        validate_review.ValidateReview().process(camera_instance)

    def test_model_product_has_no_fbx_override_warning(self):
        cube = cmds.polyCube(name="cube")[0]
        model_set = cmds.sets(cube, name="modelMain")
        model_instance = FakeInstance(self.context, model_set, {
            "instance_node": model_set,
            "families": ["fbx"],
            "publish_attributes": {},
        })
        review_instance = self._add_review_instance(model_set)

        self._collect_review(review_instance)

        options, warnings = self._fbx_overrides(model_instance)
        self.assertEqual(warnings, [])
        self.assertIs(options["cameras"], False)
        validate_review.ValidateReview().process(model_instance)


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
