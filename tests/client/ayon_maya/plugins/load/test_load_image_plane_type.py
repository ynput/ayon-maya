"""Tests whether `ImagePlaneLoader` shows a movie or an image on the plane.

The image plane `type` must follow the loaded file: Maya shows a movie only
with type Movie and an image (sequence) only with type Image File, whatever
the representation is named. Updating or switching between a movie and an
image sequence must change the type too.

WARNING: Each test creates a new scene (forcefully), discarding the current
scene.

Run with `mayapy` of the Maya version you want to test (no AYON needed):

    mayapy tests/client/ayon_maya/plugins/load/test_load_image_plane_type.py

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

IMAGE_FILE = 0
MOVIE = 2


class _Loader(object):
    def filepath_from_context(self, context):
        return context["representation"]["attrib"]["path"]


def _load_loader_module():
    """Return the `load_image_plane` module to test.

    Its AYON and Qt imports are replaced with stand-ins, because they require
    a full AYON environment and loading an image plane only uses `maya.cmds`.
    """
    stubs = {}
    for name, attributes in {
        "ayon_maya": {},
        "ayon_maya.api": {},
        "ayon_maya.api.lib": {
            "get_container_members": lambda container: cmds.sets(
                container["objectName"], query=True),
            "namespaced": lambda namespace: contextlib.nullcontext(),
            "pairwise": None,
            "set_attribute": lambda *args: None,
            "unique_namespace": lambda *args, **kwargs: "plate_",
        },
        "ayon_maya.api.pipeline": {
            "containerise": lambda name, namespace, nodes, context, loader:
                cmds.sets(nodes, name=namespace + "CON"),
        },
        "ayon_maya.api.plugin": {"Loader": _Loader},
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
            "_test_load_image_plane_type", LOADER_PATH)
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


def get_context(representation_name, path):
    return {
        "project": {"name": "test"},
        "folder": {
            "name": "sh010",
            "attrib": {"frameStart": 1001, "frameEnd": 1050},
        },
        "version": {
            "attrib": {"frameStart": 1001, "frameEnd": 1050,
                       "handleStart": 0, "handleEnd": 0},
        },
        "representation": {
            "id": "0" * 32,
            "name": representation_name,
            "attrib": {"path": path},
            "context": {"frame": "1001" if ".1001." in path else None},
            "data": {},
        },
    }


class TestImagePlaneType(unittest.TestCase):

    def setUp(self):
        cmds.file(new=True, force=True)
        cmds.playbackOptions(min=1001, max=1050)
        _, self.camera = cmds.camera()
        self.loader = load_image_plane.ImagePlaneLoader()

    def load(self, representation_name, path):
        container = self.loader.load(
            get_context(representation_name, path),
            name="plate",
            namespace=None,
            data={"camera": self.camera},
        )
        return {"objectName": container}

    def assert_type(self, container, expected):
        image_plane = cmds.ls(
            cmds.sets(container["objectName"], query=True),
            type="imagePlane")[0]
        self.assertEqual(cmds.getAttr(image_plane + ".type"), expected)

    def test_load_by_extension(self):
        for representation_name, path, expected in [
            ("mov", "plate.mov", MOVIE),
            ("mp4", "plate.mp4", MOVIE),
            ("h264_review", "plate_h264_review.mp4", MOVIE),
            ("review", "plate_review.MOV", MOVIE),
            ("png", "plate.1001.png", IMAGE_FILE),
            ("exr_preview", "plate.1001.jpg", IMAGE_FILE),
        ]:
            with self.subTest(path=path):
                cmds.file(new=True, force=True)
                _, self.camera = cmds.camera()
                container = self.load(representation_name, path)
                self.assert_type(container, expected)

    def test_update_sequence_to_movie_and_back(self):
        container = self.load("png", "plate.1001.png")
        self.assert_type(container, IMAGE_FILE)

        self.loader.update(container, get_context("h264", "plate.mp4"))
        self.assert_type(container, MOVIE)

        self.loader.switch(container, get_context("png", "plate.1001.png"))
        self.assert_type(container, IMAGE_FILE)


def run():
    """Run the tests and return whether they all passed."""
    print("Maya {}, testing: {}".format(
        cmds.about(version=True), load_image_plane.__file__))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        TestImagePlaneType)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(
        suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run()
    if IS_STANDALONE:
        maya.standalone.uninitialize()
        sys.exit(0 if success else 1)
