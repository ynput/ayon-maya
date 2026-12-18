"""Tests for the Maya review `Extract Thumbnail`.

A thumbnail set by the artist in the publisher must win over the viewport
thumbnail, so the viewport capture is skipped and `Extract Thumbnail From
Source` creates the thumbnail from the artist's image.
See: https://github.com/ynput/ayon-maya/issues/22

Run with `mayapy` of the Maya version you want to test (no AYON needed):

    mayapy tests/client/ayon_maya/plugins/publish/test_extract_thumbnail.py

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


def _get_stub_modules():
    """Return minimal stand-ins for the modules the extractor imports.

    These are only used when `ayon_maya` is not importable, since those
    modules require a full AYON environment.
    """
    class OptionalPyblishPluginMixin:
        def is_active(self, data):
            return True

    class MayaExtractorPlugin:
        log = logging.getLogger("test_extract_thumbnail")

    modules = {
        "pyblish": {},
        "pyblish.api": {"ExtractorOrder": 2.0},
        "ayon_core": {},
        "ayon_core.pipeline": {
            "OptionalPyblishPluginMixin": OptionalPyblishPluginMixin,
        },
        "ayon_maya": {},
        "ayon_maya.api": {},
        "ayon_maya.api.lib": {},
        "ayon_maya.api.plugin": {
            "MayaExtractorPlugin": MayaExtractorPlugin,
        },
    }
    stubs = {}
    for name, attrs in modules.items():
        module = types.ModuleType(name)
        module.__path__ = []
        module.__dict__.update(attrs)
        stubs[name] = module
    stubs["pyblish"].api = stubs["pyblish.api"]
    stubs["ayon_maya.api"].lib = stubs["ayon_maya.api.lib"]
    stubs["ayon_maya.api"].plugin = stubs["ayon_maya.api.plugin"]
    return stubs


def _load_extractor():
    try:
        import ayon_maya.api.plugin  # noqa: F401
        stubs = {}
    except ImportError:
        stubs = _get_stub_modules()

    path = os.path.join(
        CLIENT_DIR, "plugins", "publish", "extract_thumbnail.py")
    spec = importlib.util.spec_from_file_location(
        "_test_extract_thumbnail", path)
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


extract_thumbnail = _load_extractor()


class FakeInstance:
    name = "reviewMain"

    def __init__(self, data):
        self.data = data


class TestExtractThumbnail(unittest.TestCase):

    def test_skipped_with_thumbnail_from_publisher(self):
        instance = FakeInstance({
            "thumbnailSource": "C:/thumbnail.png",
            "representations": [],
        })
        extract_thumbnail.ExtractThumbnail().process(instance)

        self.assertEqual(instance.data["representations"], [])


if __name__ == "__main__":
    result = unittest.main(argv=[sys.argv[0], "-v"], exit=False).result
    if IS_STANDALONE:
        maya.standalone.uninitialize()
    sys.exit(0 if result.wasSuccessful() else 1)
