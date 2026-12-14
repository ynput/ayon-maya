"""Tests for handles in `ayon_maya.api.lib.reset_frame_range`.

The timeline animation range and the render range include handles based on
separate `include_handles` settings, see:
https://github.com/ynput/ayon-maya/issues/308

WARNING: Each test creates a new scene (forcefully), discarding the current
scene. When run in an interactive Maya session with unsaved changes the tests
refuse to run.

`ayon_maya` and `ayon_core` must be importable: run it from Maya launched
via AYON, or with `mayapy` and the `client` folders of both addons (and their
dependencies) on `PYTHONPATH`. No AYON server connection is needed.

    mayapy tests/client/ayon_maya/api/test_lib_frame_range.py

"""
import sys
import unittest

import maya.standalone
from maya import cmds

IS_STANDALONE = not hasattr(cmds, "about")
if IS_STANDALONE:
    maya.standalone.initialize()

from ayon_maya.api import lib  # noqa: E402

TASK_ENTITY = {
    "taskType": "Animation",
    "attrib": {
        "frameStart": 1001,
        "frameEnd": 1010,
        "handleStart": 5,
        "handleEnd": 3,
    },
}
WITH_HANDLES = (996, 1013)
WITHOUT_HANDLES = (1001, 1010)


def _project_settings(playback, render, per_task_type=None):
    return {
        "maya": {
            "include_handles": {
                "include_handles_default": playback,
                "include_handles_render_default": render,
                "per_task_type": per_task_type or [],
            }
        }
    }


class TestResetFrameRangeHandles(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not IS_STANDALONE and cmds.file(query=True, modified=True):
            raise RuntimeError(
                "Current scene has unsaved changes. Save or discard them "
                "before running these tests, as they create new scenes.")

    def setUp(self):
        cmds.file(new=True, force=True)

    def reset_frame_range(self, project_settings):
        lib.reset_frame_range(
            fps=False,
            task_entity=TASK_ENTITY,
            project_settings=project_settings,
        )
        playback = (
            cmds.playbackOptions(query=True, minTime=True),
            cmds.playbackOptions(query=True, maxTime=True),
        )
        self.assertEqual(playback, WITHOUT_HANDLES)
        animation = (
            cmds.playbackOptions(query=True, animationStartTime=True),
            cmds.playbackOptions(query=True, animationEndTime=True),
        )
        render = (
            cmds.getAttr("defaultRenderGlobals.startFrame"),
            cmds.getAttr("defaultRenderGlobals.endFrame"),
        )
        return animation, render

    def test_handles_in_playback_only(self):
        animation, render = self.reset_frame_range(
            _project_settings(playback=True, render=False))
        self.assertEqual(animation, WITH_HANDLES)
        self.assertEqual(render, WITHOUT_HANDLES)

    def test_handles_in_render_only(self):
        animation, render = self.reset_frame_range(
            _project_settings(playback=False, render=True))
        self.assertEqual(animation, WITHOUT_HANDLES)
        self.assertEqual(render, WITH_HANDLES)

    def test_task_type_overrides_defaults(self):
        per_task_type = [
            {
                "task_type": ["Lighting"],
                "include_handles": True,
                "include_handles_render": True,
            },
            {
                "task_type": ["Animation"],
                "include_handles": True,
                "include_handles_render": False,
            },
        ]
        animation, render = self.reset_frame_range(
            _project_settings(False, True, per_task_type))
        self.assertEqual(animation, WITH_HANDLES)
        self.assertEqual(render, WITHOUT_HANDLES)


def run():
    """Run the tests and return whether they all passed."""
    print("Maya {}, testing: {}".format(
        cmds.about(version=True), lib.__file__))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        TestResetFrameRangeHandles)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(
        suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run()
    if IS_STANDALONE:
        maya.standalone.uninitialize()
        sys.exit(0 if success else 1)
