"""Tests for the representation the Layout loader picks for an element.

A layout element only stores the version, so the loader picks one of its
representations: the first one in `LayoutLoader.repre_order_by_name` that
the element's loader supports. The server and the element loader are mocked.

Needs an AYON environment (`ayon_core` and `ayon_maya` importable), the
tests are skipped without it. Run with `mayapy` from that environment, or
from Maya's Script Editor launched via AYON:

    import runpy
    runpy.run_path(
        r"path/to/ayon-maya/tests/client/ayon_maya/plugins/test_load_layout.py",
        run_name="__main__"
    )

"""
import os
import sys
import unittest
import importlib.util
from unittest import mock

import maya.standalone
from maya import cmds

IS_STANDALONE = not hasattr(cmds, "about")
if IS_STANDALONE:
    maya.standalone.initialize()

try:
    import ayon_maya.api  # noqa: F401
    HAS_AYON = True
except ImportError:
    HAS_AYON = False

PLUGINS_DIR = os.path.abspath(os.path.join(
    os.path.dirname(__file__),
    "..", "..", "..", "..", "client", "ayon_maya", "plugins"))

VERSION_ID = "a" * 32


def _import_plugin_module(relative_path):
    path = os.path.join(PLUGINS_DIR, relative_path)
    name = "_test_" + os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


if HAS_AYON:
    load_layout = _import_plugin_module(
        os.path.join("load", "load_layout.py"))


def make_loader(supported_names):
    class FakeLoader:
        @classmethod
        def is_compatible_loader(cls, context):
            return context["representation"]["name"] in supported_names

    return FakeLoader


def repre_context(name):
    return {
        "version": {"id": VERSION_ID},
        "representation": {"id": name * 8, "name": name},
    }


@unittest.skipUnless(
    HAS_AYON, "needs an AYON environment (ayon_core and ayon_maya)")
class TestLayoutLoaderRepresentation(unittest.TestCase):

    def get_loaded_representation(self, supported_names, repre_names):
        loaded = []

        def load_with_repre_context(loader, repre_context, namespace):
            loaded.append(repre_context["representation"]["name"])
            return []

        element = {
            "version": VERSION_ID,
            "product_base_type": "model",
            "instance_name": "model_01_",
        }
        repre_contexts_by_version_id = {
            VERSION_ID: [repre_context(name) for name in repre_names]
        }
        loaders = {"ReferenceLoader": make_loader(supported_names)}
        with mock.patch.object(load_layout, "get_loaders_by_name",
                               return_value=loaders), \
                mock.patch.object(load_layout, "load_with_repre_context",
                                  load_with_repre_context):
            load_layout.LayoutLoader()._process_element(
                element, repre_contexts_by_version_id)
        return loaded

    def test_loads_most_preferred_representation(self):
        loaded = self.get_loaded_representation(
            {"abc", "ma", "usd"}, ["ma", "usd", "abc"])
        self.assertEqual(loaded, ["abc"])

    def test_skips_unsupported_representations(self):
        loaded = self.get_loaded_representation(
            {"ma", "usd"}, ["ma", "fbx", "abc", "usd"])
        self.assertEqual(loaded, ["usd"])


if __name__ == "__main__":
    result = unittest.main(argv=[sys.argv[0], "-v"], exit=False).result
    if IS_STANDALONE:
        exit_code = 0 if result.wasSuccessful() else 1
        maya.standalone.uninitialize()
        os._exit(exit_code)
