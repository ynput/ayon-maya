"""Tests for the frame range `ImagePlaneLoader` sets on the image plane.

The image plane must cover the loaded media's frame range including handles,
so the handle frames show in e.g. a review playblast. A movie must be offset
so its first frame lines up with the start frame of that range.
See: https://github.com/ynput/ayon-maya/issues/492

WARNING: Each test creates a new scene (forcefully), discarding the current
scene.

Run with `mayapy` of the Maya version you want to test (no AYON needed):

    mayapy tests/client/ayon_maya/plugins/load/test_load_image_plane.py

"""
import importlib.util
import os
import sys
import types
import unittest

import maya.standalone
from maya import cmds

IS_STANDALONE = not hasattr(cmds, "about")
if IS_STANDALONE:
    maya.standalone.initialize()


REPO_ROOT = os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "..", ".."))
LOADER_PATH = os.path.join(
    REPO_ROOT, "client", "ayon_maya", "plugins", "load",
    "load_image_plane.py")

VERSION_RANGE = {
    "frameStart": 1001, "frameEnd": 1100, "handleStart": 10, "handleEnd": 10
}
FOLDER_RANGE = {
    "frameStart": 1001, "frameEnd": 1050, "handleStart": 5, "handleEnd": 8
}
NO_RANGE = {
    "frameStart": None, "frameEnd": None,
    "handleStart": None, "handleEnd": None
}


def _load_loader_module():
    """Return the `load_image_plane` module to test.

    Its AYON and Qt imports are replaced with stand-ins, because they require
    a full AYON environment and the tested frame range logic only uses
    `maya.cmds`.
    """
    stubs = {}
    for name, attributes in {
        "ayon_maya": {},
        "ayon_maya.api": {},
        "ayon_maya.api.lib": dict.fromkeys((
            "get_container_members", "namespaced", "pairwise",
            "set_attribute", "unique_namespace")),
        "ayon_maya.api.pipeline": {"containerise": None},
        "ayon_maya.api.plugin": {"Loader": object},
        "qtpy": {
            "QtCore": types.SimpleNamespace(),
            "QtWidgets": types.SimpleNamespace(QDialog=object),
        },
    }.items():
        stub = types.ModuleType(name)
        stub.__path__ = []
        stub.__dict__.update(attributes)
        stubs[name] = stub
    stubs["ayon_maya.api"].plugin = stubs["ayon_maya.api.plugin"]

    originals = {name: sys.modules.get(name) for name in stubs}
    sys.modules.update(stubs)
    try:
        spec = importlib.util.spec_from_file_location(
            "_test_load_image_plane", LOADER_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        for name, original in originals.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original
    return module


load_image_plane = _load_loader_module()


class TestImagePlaneFrameRange(unittest.TestCase):

    def setUp(self):
        cmds.file(new=True, force=True)
        # Scene playback range without handles, like ayon-maya sets it.
        cmds.playbackOptions(min=1001, max=1100,
                             animationStartTime=991, animationEndTime=1110)
        _, camera = cmds.camera()
        _, self.image_plane = cmds.imagePlane(camera=camera)
        self.loader = load_image_plane.ImagePlaneLoader()

    def set_frame_range(self, version_attrib, folder_attrib=FOLDER_RANGE):
        context = {
            "version": {"attrib": version_attrib},
            "folder": {"attrib": folder_attrib},
        }
        return self.loader._set_frame_range(self.image_plane, context)

    def assert_image_plane(self, **expected):
        for attr, value in expected.items():
            plug = "{}.{}".format(self.image_plane, attr)
            self.assertEqual(cmds.getAttr(plug), value, plug)

    def test_version_range_with_handles(self):
        self.assertEqual(self.set_frame_range(VERSION_RANGE), (991, 1110))
        self.assert_image_plane(frameIn=991, frameOut=1110, frameOffset=0)

    def test_folder_range_when_version_has_none(self):
        self.assertEqual(self.set_frame_range(NO_RANGE), (996, 1058))
        self.assert_image_plane(frameIn=996, frameOut=1058, frameOffset=0)

    def test_missing_handles(self):
        version_attrib = dict(VERSION_RANGE, handleStart=None, handleEnd=None)
        self.assertEqual(self.set_frame_range(version_attrib), (1001, 1100))

    def test_movie_starts_at_start_frame(self):
        cmds.setAttr(self.image_plane + ".type", 2)
        self.set_frame_range(VERSION_RANGE)
        self.assert_image_plane(frameIn=991, frameOut=1110, frameOffset=-990)


def run():
    """Run the tests and return whether they all passed."""
    print("Maya {}, testing: {}".format(
        cmds.about(version=True), load_image_plane.__file__))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        TestImagePlaneFrameRange)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(
        suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run()
    if IS_STANDALONE:
        maya.standalone.uninitialize()
        sys.exit(0 if success else 1)
