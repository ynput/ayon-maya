"""Tests for the aiStandIn look assignments of the Look Assigner.

Arnold renders the shader connected to a shading engine's `aiSurfaceShader`
over its `surfaceShader`, so the aiStandIn operator must assign that shader.
See: https://github.com/ynput/ayon-maya/issues/175

WARNING: The tests create a new scene (forcefully), discarding the current
scene.

Run with `mayapy` of a Maya version with Arnold (MtoA) installed:

    mayapy tests/client/ayon_maya/tools/mayalookassigner/test_arnold_standin.py

"""
import os
import sys
import types
import unittest
import importlib.util
from collections import defaultdict

import maya.standalone
from maya import cmds

IS_STANDALONE = not hasattr(cmds, "about")
if IS_STANDALONE:
    maya.standalone.initialize()


REPO_ROOT = os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "..", ".."))
ARNOLD_STANDIN_PATH = os.path.join(
    REPO_ROOT, "client", "ayon_maya", "tools", "mayalookassigner",
    "arnold_standin.py")
PACKAGE = "ayon_maya.tools.mayalookassigner"


def _load_arnold_standin():
    """Return the `arnold_standin` module to test.

    Use the `ayon_maya` of the current session when it is importable (e.g.
    Maya launched via AYON). Otherwise, load `arnold_standin.py` from this
    repository with stand-ins for the AYON modules it imports, which the
    tested function does not use.
    """
    try:
        from ayon_maya.tools.mayalookassigner import arnold_standin
        return arnold_standin
    except ImportError:
        pass

    stubs = {}
    for name in ("ayon_maya", "ayon_maya.tools", PACKAGE):
        stub = types.ModuleType(name)
        stub.__path__ = []
        stubs[name] = stub
    for name in ("ayon_api", "ayon_maya.api", PACKAGE + ".lib"):
        stubs[name] = types.ModuleType(name)
    stubs["ayon_core.pipeline"] = types.ModuleType("ayon_core.pipeline")
    stubs["ayon_core.pipeline"].get_current_project_name = None
    stubs[PACKAGE + ".alembic"] = types.ModuleType(PACKAGE + ".alembic")
    stubs[PACKAGE + ".alembic"].get_alembic_ids_cache = None
    stubs[PACKAGE + ".usd"] = types.ModuleType(PACKAGE + ".usd")
    stubs[PACKAGE + ".usd"].is_usd_lib_supported = None
    stubs[PACKAGE + ".usd"].get_usd_ids_cache = None
    try:
        import attr  # noqa: F401
    except ImportError:
        stubs["attr"] = types.ModuleType("attr")
        stubs["attr"].s = lambda cls: cls
        stubs["attr"].ib = lambda **kwargs: kwargs.get("default")

    originals = {name: sys.modules.get(name) for name in stubs}
    sys.modules.update(stubs)
    try:
        spec = importlib.util.spec_from_file_location(
            PACKAGE + ".arnold_standin", ARNOLD_STANDIN_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        for name, original in originals.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original
    return module


def _load_mtoa():
    try:
        cmds.loadPlugin("mtoa", quiet=True)
    except RuntimeError:
        return False
    return True


arnold_standin = _load_arnold_standin()


@unittest.skipUnless(_load_mtoa(), "Arnold (MtoA) is not available")
class TestShadingEngineAssignments(unittest.TestCase):

    def setUp(self):
        cmds.file(new=True, force=True)
        self.shading_engine = cmds.sets(
            name="testSG", renderable=True, noSurfaceShader=True, empty=True)
        self.lambert = cmds.shadingNode("lambert", asShader=True)
        cmds.connectAttr(self.lambert + ".outColor",
                         self.shading_engine + ".surfaceShader")

    def get_assignments(self):
        assignments = defaultdict(list)
        arnold_standin.shading_engine_assignments(
            shading_engine=self.shading_engine,
            attribute="surfaceShader",
            nodes=["/root/mesh"],
            assignments=assignments
        )
        return assignments["/root/mesh"]

    def test_surface_shader(self):
        self.assertEqual(self.get_assignments(),
                         ["shader='{}'".format(self.lambert)])

    def test_ai_surface_shader(self):
        ai_shader = cmds.shadingNode("aiStandardSurface", asShader=True)
        cmds.connectAttr(ai_shader + ".outColor",
                         self.shading_engine + ".aiSurfaceShader")
        self.assertEqual(self.get_assignments(),
                         ["shader='{}'".format(ai_shader)])


def run():
    """Run the tests and return whether they all passed."""
    print("Maya {}, testing: {}".format(
        cmds.about(version=True), arnold_standin.__file__))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(
        TestShadingEngineAssignments)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(
        suite)
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run()
    if IS_STANDALONE:
        maya.standalone.uninitialize()
        sys.exit(0 if success else 1)
