"""Tests for the `Validate Frame Range` repair on Maya instance nodes.

A review nested in another product (e.g. a layout or model) passes its frame
range to that product, so the repair must set the frame range on the review
instance node. See: https://github.com/ynput/ayon-maya/issues/56

WARNING: Each test creates a new scene (forcefully), discarding the current
scene. When run in an interactive Maya session with unsaved changes the tests
refuse to run.

Run with `mayapy` of the Maya version you want to test (no AYON needed):

    mayapy tests/client/ayon_maya/plugins/publish/test_validate_frame_range.py

Or from Maya's Script Editor (Python), e.g. launched via AYON so the
`ayon_maya` of that session is used by the plug-ins:

    import runpy
    runpy.run_path(
        r"path/to/ayon-maya/tests/client/ayon_maya/plugins/publish/test_validate_frame_range.py",
        run_name="__main__"
    )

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
PUBLISH_PLUGINS_DIR = os.path.join(
    REPO_ROOT, "client", "ayon_maya", "plugins", "publish")

CONTEXT_DATA = {
    "frameStart": 1001,
    "frameEnd": 1100,
    "handleStart": 5,
    "handleEnd": 5,
    "frameStartHandle": 996,
    "frameEndHandle": 1105,
    "fps": 25.0,
}


def _get_stub_modules():
    """Return minimal stand-ins for the modules the plug-ins import.

    These are only used when `ayon_maya` is not importable, since those
    modules require a full AYON environment.
    """
    class Plugin:
        log = logging.getLogger("test_validate_frame_range")

    class OptionalPyblishPluginMixin:
        def is_active(self, data):
            return True

    class PublishValidationError(Exception):
        def __init__(self, message, title=None):
            super().__init__(message)

    modules = {
        "pyblish": {},
        "pyblish.api": {"CollectorOrder": 0},
        "ayon_api": {},
        "ayon_core": {},
        "ayon_core.pipeline": {"KnownPublishError": RuntimeError},
        "ayon_core.pipeline.publish": {
            "OptionalPyblishPluginMixin": OptionalPyblishPluginMixin,
            "PublishValidationError": PublishValidationError,
            "RepairAction": object,
            "ValidateContentsOrder": 0,
        },
        "ayon_maya": {},
        "ayon_maya.api": {},
        "ayon_maya.api.lib": {"get_attribute_input": lambda attr: None},
        "ayon_maya.api.lib_rendersetup": {
            "get_attr_in_layer": None,
            "get_attr_overrides": None,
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


def _load_publish_plugins(*names):
    """Return the publish plug-in modules of this repository by name."""
    try:
        import ayon_maya.api.plugin  # noqa: F401
        stubs = {}
    except ImportError:
        stubs = _get_stub_modules()

    originals = {name: sys.modules.get(name) for name in stubs}
    sys.modules.update(stubs)
    try:
        modules = []
        for name in names:
            spec = importlib.util.spec_from_file_location(
                "_test_{}".format(name),
                os.path.join(PUBLISH_PLUGINS_DIR, "{}.py".format(name)))
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            modules.append(module)
    finally:
        for name, original in originals.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original
    return modules


collect_review, validate_frame_range = _load_publish_plugins(
    "collect_review", "validate_frame_range")


class _CmdsWithActiveEditor:
    """`maya.cmds` returning a fixed active editor for `cmds.playblast`.

    `mayapy` has no viewport to query the active editor from.
    """

    def __getattr__(self, name):
        return getattr(cmds, name)

    @staticmethod
    def playblast(**kwargs):
        return "modelPanel4"


collect_review.cmds = _CmdsWithActiveEditor()


class Context(list):
    def __init__(self, data):
        super().__init__()
        self.data = data


class CreatedInstance(dict):
    @property
    def product_base_type(self):
        return self["productBaseType"]


class Instance:
    """Publish instance, added with its created instance to the context."""
    def __init__(self, context, name, data):
        self.context = context
        self.name = name
        self.data = dict(data, name=name)
        context.append(self)
        context.data["create_context"].instances.append(
            CreatedInstance(self.data, active=True))


class TestValidateFrameRangeRepair(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not IS_STANDALONE and cmds.file(query=True, modified=True):
            raise RuntimeError(
                "Current scene has unsaved changes. Save or discard them "
                "before running these tests, as they create new scenes.")

    def setUp(self):
        cmds.file(new=True, force=True)
        self.create_context = types.SimpleNamespace(instances=[])
        self.context = Context(
            dict(CONTEXT_DATA, create_context=self.create_context))

    def tearDown(self):
        cmds.file(new=True, force=True)

    # region Helpers
    def add_wrong_frame_range(self, node):
        for attr, value in (
            ("frameStart", 1), ("frameEnd", 50),
            ("handleStart", 0), ("handleEnd", 0),
        ):
            cmds.addAttr(node, longName=attr, attributeType="double")
            cmds.setAttr("{}.{}".format(node, attr), value)

    def create_review_node(self, name, members):
        """Create a review instance node with a wrong frame range."""
        node = cmds.sets(members, name=name)
        self.add_wrong_frame_range(node)
        return node

    def create_review_instance(self, product_name, node):
        return Instance(self.context, product_name, {
            "instance_node": node,
            "setMembers": cmds.ls(cmds.sets(node, query=True), long=True),
            "productBaseType": "review",
            "families": ["review.playblast", "review"],
            "frameStart": 1,
            "frameEnd": 50,
            "handleStart": 0,
            "handleEnd": 0,
            "frameStartHandle": 1,
            "frameEndHandle": 50,
            "step": 1.0,
            "review_width": 0,
            "review_height": 0,
            "isolate": False,
            "transparency": "preset",
            "publish_attributes": {},
        })

    def create_nested_review(self, product_name):
        """Create a layout instance nested in a review and collect it.

        Returns:
            Instance: The layout instance, after `Collect Review Data`.
        """
        layout_node = cmds.sets(empty=True, name="layoutMain")
        layout = Instance(self.context, product_name, {
            "instance_node": layout_node,
            "productBaseType": "layout",
            "families": [],
            "publish_attributes": {},
        })
        camera = cmds.camera()[0]
        review_node = self.create_review_node(
            "reviewMain", [layout_node, camera])
        review = self.create_review_instance("reviewMain", review_node)

        collect_review.CollectReview().process(review)
        self.assertIn("review.playblast", layout.data["families"])
        # Like `Remove Marked Instances`
        self.assertTrue(review.data["remove"])
        self.context.remove(review)
        return layout

    def assert_frame_range_repaired(self, node):
        for attr, value in (
            ("frameStart", 1001), ("frameEnd", 1100),
            ("handleStart", 5), ("handleEnd", 5),
        ):
            self.assertEqual(
                cmds.getAttr("{}.{}".format(node, attr)), value, attr)
    # endregion

    def test_repair_review(self):
        node = self.create_review_node("reviewMain", [cmds.camera()[0]])
        review = self.create_review_instance("reviewMain", node)

        validate_frame_range.ValidateFrameRange.repair(review)
        self.assert_frame_range_repaired("reviewMain")

    def test_repair_review_node_named_differently(self):
        node = self.create_review_node("reviewMain", [cmds.camera()[0]])
        review = self.create_review_instance("reviewRenamed", node)

        validate_frame_range.ValidateFrameRange.repair(review)
        self.assert_frame_range_repaired("reviewMain")

    def test_repair_product_with_frame_range_and_nested_review(self):
        product = self.create_nested_review("layoutMain")
        self.add_wrong_frame_range("layoutMain")

        validate_frame_range.ValidateFrameRange.repair(product)
        self.assert_frame_range_repaired("reviewMain")
        self.assertEqual(cmds.getAttr("layoutMain.frameStart"), 1)

    def test_repair_layout_with_nested_review(self):
        layout = self.create_nested_review("layoutMain")
        with self.assertRaises(validate_frame_range.PublishValidationError):
            validate_frame_range.ValidateFrameRange().process(layout)

        validate_frame_range.ValidateFrameRange.repair(layout)
        self.assert_frame_range_repaired("reviewMain")
        self.assertFalse(
            cmds.attributeQuery("frameStart", node="layoutMain", exists=True))

    def test_repair_layout_node_named_differently_with_nested_review(self):
        layout = self.create_nested_review("layoutRenamed")

        validate_frame_range.ValidateFrameRange.repair(layout)
        self.assert_frame_range_repaired("reviewMain")

    def test_repair_product_with_frame_range_in_inactive_review(self):
        product_node = cmds.sets(empty=True, name="pointcacheMain")
        self.add_wrong_frame_range(product_node)
        product = Instance(self.context, "pointcacheMain", {
            "instance_node": product_node,
            "productBaseType": "pointcache",
            "families": ["pointcache"],
        })
        review_node = self.create_review_node("reviewMain", [product_node])
        self.create_context.instances.append(CreatedInstance(
            instance_node=review_node, productBaseType="review", active=False))

        validate_frame_range.ValidateFrameRange.repair(product)
        self.assert_frame_range_repaired("pointcacheMain")
        self.assertEqual(cmds.getAttr("reviewMain.frameStart"), 1)


def run():
    """Run the tests and return whether they all passed."""
    print("Maya {}, testing: {}".format(
        cmds.about(version=True), PUBLISH_PLUGINS_DIR))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        TestValidateFrameRangeRepair)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(
        suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run()
    if IS_STANDALONE:
        maya.standalone.uninitialize()
        sys.exit(0 if success else 1)
