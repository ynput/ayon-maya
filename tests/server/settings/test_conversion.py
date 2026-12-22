"""Tests for Maya server settings overrides conversion.

Plain Python, no AYON server or Maya needed:

    python tests/server/settings/test_conversion.py

"""
import copy
import importlib.util
import os
import sys
import unittest

REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", ".."))
CONVERSION_PATH = os.path.join(
    REPO_ROOT, "server", "settings", "conversion.py")

_spec = importlib.util.spec_from_file_location(
    "_test_settings_conversion", CONVERSION_PATH)
conversion = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(conversion)


class TestIncludeHandlesRenderConversion(unittest.TestCase):

    def test_old_values_seed_render_values(self):
        overrides = {
            "include_handles": {
                "include_handles_default": True,
                "per_task_type": [
                    {"task_type": ["Animation"], "include_handles": False},
                    {"task_type": ["Layout"], "include_handles": True},
                ],
            }
        }
        result = conversion.convert_settings_overrides("0.6.16", overrides)
        include_handles = result["include_handles"]
        self.assertIs(include_handles["include_handles_render_default"], True)
        self.assertEqual(
            [item["include_handles_render"]
             for item in include_handles["per_task_type"]],
            [False, True],
        )

    def test_new_values_are_kept(self):
        overrides = {
            "include_handles": {
                "include_handles_default": True,
                "include_handles_render_default": False,
                "per_task_type": [{
                    "task_type": ["Animation"],
                    "include_handles": False,
                    "include_handles_render": True,
                }],
            }
        }
        expected = copy.deepcopy(overrides)
        result = conversion.convert_settings_overrides("0.6.17", overrides)
        self.assertEqual(result, expected)

    def test_render_default_left_at_default_is_kept(self):
        # Overrides only store values that differ from the defaults, so a
        # render default left at its default has no key of its own.
        for version in ("0.6.17-dev", "0.6.17", "0.6.18"):
            with self.subTest(version=version):
                overrides = {
                    "include_handles": {"include_handles_default": True}
                }
                expected = copy.deepcopy(overrides)
                result = conversion.convert_settings_overrides(
                    version, overrides)
                self.assertEqual(result, expected)

    def test_without_include_handles_overrides(self):
        result = conversion.convert_settings_overrides(
            "0.6.16", {"dirmap": {"enabled": True}})
        self.assertEqual(result, {"dirmap": {"enabled": True}})


class TestRedshiftGIConversion(unittest.TestCase):

    @staticmethod
    def _engine_overrides():
        return {
            "render_settings": {
                "redshift_renderer": {"primary_gi_engine": "4"}
            }
        }

    def test_old_engine_enables_gi(self):
        result = conversion.convert_settings_overrides(
            "0.4.5", self._engine_overrides())
        redshift = result["render_settings"]["redshift_renderer"]
        self.assertIs(redshift["gi_enabled"], True)

    def test_gi_left_disabled_is_kept(self):
        for version in ("0.4.6", "0.6.16", "0.6.17-dev"):
            with self.subTest(version=version):
                overrides = self._engine_overrides()
                expected = copy.deepcopy(overrides)
                result = conversion.convert_settings_overrides(
                    version, overrides)
                self.assertEqual(result, expected)


class TestModelExtractorFamiliesConversion(unittest.TestCase):

    def test_model_becomes_maya_model(self):
        for plugin_name in ("ExtractAlembic", "ExtractGPUCache"):
            with self.subTest(plugin_name=plugin_name):
                result = conversion.convert_settings_overrides("0.6.17", {
                    "publish": {
                        plugin_name: {"families": ["pointcache", "model"]}
                    }
                })
                self.assertEqual(
                    result["publish"][plugin_name]["families"],
                    ["pointcache", "mayaModel"],
                )

    def test_families_without_model_are_kept(self):
        overrides = {
            "publish": {"ExtractAlembic": {"families": ["pointcache"]}}
        }
        expected = copy.deepcopy(overrides)
        result = conversion.convert_settings_overrides("0.6.17", overrides)
        self.assertEqual(result, expected)


if __name__ == "__main__":
    result = unittest.main(exit=False, verbosity=2).result
    sys.exit(0 if result.wasSuccessful() else 1)
