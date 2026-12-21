"""Tests for `ImagePlaneLoader` on orthographic cameras.

Like Maya's own image plane creation, an image plane loaded for an
orthographic camera must not be attached to the camera, but placed in the
scene facing the camera, so it can be used as modeling reference in all
views. Perspective cameras keep an attached image plane.
See: https://github.com/ynput/ayon-maya/issues/119

WARNING: Each test creates a new scene (forcefully), discarding the current
scene.

Run with `mayapy` of the Maya version you want to test (no AYON needed):

    mayapy tests/client/ayon_maya/plugins/load/test_load_image_plane_orthographic.py

"""
import contextlib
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
        "ayon_maya.api.lib": {
            "get_container_members": None,
            "namespaced": lambda namespace: contextlib.nullcontext(),
            "pairwise": None,
            "set_attribute": None,
            "unique_namespace": lambda *args, **kwargs: "test_",
        },
        "ayon_maya.api.pipeline": {
            "containerise": lambda **kwargs: kwargs["nodes"]
        },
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
            "_test_load_image_plane_orthographic", LOADER_PATH)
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


class TestImagePlaneOrthographic(unittest.TestCase):

    def setUp(self):
        cmds.file(new=True, force=True)
        self.loader = load_image_plane.ImagePlaneLoader()
        self.loader.filepath_from_context = lambda context: "plate.png"

    def load(self, camera):
        context = {
            "folder": {"name": "sh010", "attrib": {}},
            "version": {"attrib": {"frameStart": 1001, "frameEnd": 1100}},
            "representation": {
                "name": "png", "context": {"ext": "png"}, "data": {}
            },
        }
        transform, shape = self.loader.load(
            context, "plateMain", None, {"camera": camera})
        transform = cmds.listRelatives(shape, parent=True, fullPath=True)[0]
        return transform, shape

    def assert_vectors_equal(self, first, second):
        for a, b in zip(first, second):
            self.assertAlmostEqual(a, b, places=4)

    def assert_faces_camera(self, transform, shape, camera, translation):
        camera_transform = cmds.listRelatives(camera, parent=True)[0]
        self.assertEqual(cmds.imagePlane(shape, query=True, camera=True),
                         [""])
        self.assertEqual(cmds.listRelatives(transform, parent=True), None)
        self.assert_vectors_equal(
            cmds.xform(transform, query=True, worldSpace=True,
                       rotation=True),
            cmds.xform(camera_transform, query=True, worldSpace=True,
                       rotation=True))
        self.assert_vectors_equal(
            cmds.xform(transform, query=True, worldSpace=True,
                       translation=True),
            translation)
        width = cmds.getAttr(camera + ".orthographicWidth")
        self.assertAlmostEqual(cmds.getAttr(shape + ".width"), width)
        self.assertEqual(
            cmds.listConnections(shape + ".lookThroughCamera", shapes=True),
            [camera])

    def test_default_orthographic_camera(self):
        for camera in ("topShape", "frontShape", "sideShape"):
            with self.subTest(camera=camera):
                transform, shape = self.load(camera)
                # Default views keep the image plane at the origin.
                self.assert_faces_camera(
                    transform, shape, camera, (0.0, 0.0, 0.0))

    def test_custom_orthographic_camera(self):
        camera_transform, camera = cmds.camera(orthographic=True)
        cmds.setAttr(camera + ".orthographicWidth", 42.0)
        group = cmds.group(camera_transform)
        cmds.xform(group, translation=(1, 2, 3), rotation=(0, 45, 0))
        cmds.xform(camera_transform, translation=(5, 6, 7),
                   rotation=(10, 20, 30))
        # Maya places the image plane 5 units in front of the camera.
        locator = cmds.spaceLocator()[0]
        cmds.parent(locator, camera_transform, relative=True)
        cmds.setAttr(locator + ".translateZ", -5)
        camera_position = cmds.xform(
            locator, query=True, worldSpace=True, translation=True)

        transform, shape = self.load(camera)
        self.assert_faces_camera(transform, shape, camera, camera_position)

    def test_perspective_camera_is_attached(self):
        transform, shape = self.load("perspShape")
        self.assertEqual(cmds.imagePlane(shape, query=True, camera=True),
                         ["perspShape"])


def run():
    """Run the tests and return whether they all passed."""
    print("Maya {}, testing: {}".format(
        cmds.about(version=True), load_image_plane.__file__))
    suite = unittest.TestLoader().loadTestsFromTestCase(
        TestImagePlaneOrthographic)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run()
    if IS_STANDALONE:
        sys.exit(0 if success else 1)
