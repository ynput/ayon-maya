"""Tests whether `ImagePlaneLoader` shows a single still image.

With "Use Image Sequence" (`useFrameExtension`) enabled Maya looks for a
frame numbered file, so a single still image shows as missing. It must only
be enabled for image sequences and movies, also after an update.

WARNING: Each test creates a new scene (forcefully), discarding the current
scene.

Run with `mayapy` of the Maya version you want to test (no AYON needed):

    mayapy tests/client/ayon_maya/plugins/load/test_load_image_plane_still_image.py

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


def _load_loader_module():
    """Return the `load_image_plane` module to test.

    Its AYON and Qt imports are replaced with stand-ins, because they require
    a full AYON environment and the tested logic only uses `maya.cmds`.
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
            "_test_load_image_plane_still_image", LOADER_PATH)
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

STILL = {"context": {"frame": None, "ext": "png"}}
SEQUENCE = {"context": {"frame": "1001", "ext": "png"}}
MOVIE = {"context": {"ext": "mov"}}


class TestImagePlaneStillImage(unittest.TestCase):

    def setUp(self):
        cmds.file(new=True, force=True)
        _, camera = cmds.camera()
        _, self.image_plane = cmds.imagePlane(camera=camera)
        cmds.setAttr(self.image_plane + ".useFrameExtension", True)

    def use_frame_extension(self, representation):
        load_image_plane.ImagePlaneLoader._set_use_frame_extension(
            self.image_plane, representation)
        return cmds.getAttr(self.image_plane + ".useFrameExtension")

    def test_still_image(self):
        self.assertFalse(self.use_frame_extension(STILL))

    def test_sequence(self):
        self.assertTrue(self.use_frame_extension(SEQUENCE))

    def test_movie(self):
        cmds.setAttr(self.image_plane + ".type", 2)
        self.assertTrue(self.use_frame_extension(MOVIE))

    def test_update_still_to_sequence_and_back(self):
        self.assertFalse(self.use_frame_extension(STILL))
        self.assertTrue(self.use_frame_extension(SEQUENCE))
        self.assertFalse(self.use_frame_extension(STILL))


def run():
    """Run the tests and return whether they all passed."""
    print("Maya {}, testing: {}".format(
        cmds.about(version=True), load_image_plane.__file__))
    suite = unittest.TestLoader().loadTestsFromTestCase(
        TestImagePlaneStillImage)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run()
    if IS_STANDALONE:
        sys.exit(0 if success else 1)
