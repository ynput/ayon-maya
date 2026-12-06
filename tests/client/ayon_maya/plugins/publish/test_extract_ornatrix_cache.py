"""Tests for the frame range of `ExtractOxCache`.

Without frame range creator attributes (e.g. Ornatrix rig instances) the
exported range comes from the instance's task, not the current context task.

WARNING: Creates a new scene (forcefully), discarding the current scene. When
run in an interactive Maya session with unsaved changes the tests refuse to
run.

`ayon_maya` and `ayon_core` must be importable: run it from Maya launched
via AYON, or with `mayapy` and the `client` folders of both addons (and their
dependencies) on `PYTHONPATH`. Ornatrix and an AYON server connection are not
needed.

    mayapy tests/client/ayon_maya/plugins/publish/test_extract_ornatrix_cache.py

"""
import sys
import unittest
from unittest import mock

import maya.standalone
from maya import cmds

IS_STANDALONE = not hasattr(cmds, "about")
if IS_STANDALONE:
    maya.standalone.initialize()

from ayon_maya.api import lib  # noqa: E402
from ayon_maya.plugins.publish import extract_ornatrix_cache  # noqa: E402

INSTANCE_TASK_ENTITY = {
    "taskType": "Animation",
    "attrib": {
        "frameStart": 1001,
        "frameEnd": 1010,
        "handleStart": 0,
        "handleEnd": 0,
    },
}
CONTEXT_TASK_ENTITY = {
    "taskType": "Animation",
    "attrib": {
        "frameStart": 1,
        "frameEnd": 50,
        "handleStart": 0,
        "handleEnd": 0,
    },
}
PROJECT_SETTINGS = {
    "maya": {
        "include_handles": {
            "include_handles_default": False,
            "per_task_type": [],
        }
    }
}


class FakeInstance:
    def __init__(self, data):
        self.data = data


class TestExtractOxCacheFrameRange(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not IS_STANDALONE and cmds.file(query=True, modified=True):
            raise RuntimeError(
                "Current scene has unsaved changes. Save or discard them "
                "before running these tests, as they create new scenes.")

    def setUp(self):
        cmds.file(new=True, force=True)
        self.node = cmds.createNode("transform")

    def extract_options(self, creator_attributes):
        instance = FakeInstance({
            "creator_attributes": creator_attributes,
            "taskEntity": INSTANCE_TASK_ENTITY,
        })
        plugin = extract_ornatrix_cache.ExtractOxCache()
        with mock.patch.object(
            lib, "get_current_task_entity", return_value=CONTEXT_TASK_ENTITY
        ), mock.patch.object(
            lib, "get_current_project_name", return_value="test"
        ), mock.patch.object(
            lib, "get_project_settings", return_value=PROJECT_SETTINGS
        ), mock.patch.object(extract_ornatrix_cache.cmds, "file") as file:
            plugin._extract(instance, [self.node], "ornatrix.abc")

        options_str = file.call_args.kwargs["options"]
        return dict(item.split("=", 1) for item in options_str.split(";"))

    def test_frame_range_from_instance_task(self):
        options = self.extract_options({})
        self.assertEqual(
            (options["fromTime"], options["toTime"]), ("1001", "1010"))

    def test_frame_range_from_creator_attributes(self):
        options = self.extract_options({"frameStart": 5, "frameEnd": 20})
        self.assertEqual(
            (options["fromTime"], options["toTime"]), ("5", "20"))


def run():
    """Run the tests and return whether they all passed."""
    print("Maya {}, testing: {}".format(
        cmds.about(version=True), extract_ornatrix_cache.__file__))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        TestExtractOxCacheFrameRange)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(
        suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run()
    if IS_STANDALONE:
        maya.standalone.uninitialize()
        sys.exit(0 if success else 1)
