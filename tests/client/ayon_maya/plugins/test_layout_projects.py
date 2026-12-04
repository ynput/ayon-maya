"""Tests for layouts with products loaded from other (library) projects.

Extract Layout must write the project of each loaded container into the
layout JSON and query each project only once, and the Layout loader must
look up each element in that project (the layout's own project when the
element has none, like layouts published before). The server is mocked.
See: https://github.com/ynput/ayon-maya/issues/209

WARNING: Each test creates a new scene (forcefully), discarding the current
scene.

Needs an AYON environment (`ayon_core` and `ayon_maya` importable), the
tests are skipped without it. Run with `mayapy` from that environment, or
from Maya's Script Editor launched via AYON:

    import runpy
    runpy.run_path(
        r"path/to/ayon-maya/tests/client/ayon_maya/plugins/test_layout_projects.py",
        run_name="__main__"
    )

"""
import os
import sys
import json
import shutil
import types
import tempfile
import unittest
import importlib.util
from unittest import mock

import maya.standalone
from maya import cmds

IS_STANDALONE = not hasattr(cmds, "about")
if IS_STANDALONE:
    maya.standalone.initialize()

try:
    from ayon_maya.api.pipeline import containerise, ls
    HAS_AYON = True
except ImportError:
    HAS_AYON = False

PLUGINS_DIR = os.path.abspath(os.path.join(
    os.path.dirname(__file__),
    "..", "..", "..", "..", "client", "ayon_maya", "plugins"))

CURRENT_PROJECT = "current_project"
LIBRARY_PROJECT = "library_project"


def _import_plugin_module(relative_path):
    path = os.path.join(PLUGINS_DIR, relative_path)
    name = "_test_" + os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


if HAS_AYON:
    extract_layout = _import_plugin_module(
        os.path.join("publish", "extract_layout.py"))
    load_layout = _import_plugin_module(
        os.path.join("load", "load_layout.py"))

requires_ayon = unittest.skipUnless(
    HAS_AYON, "needs an AYON environment (ayon_core and ayon_maya)")


class FakeServer:
    """Entities per project, records the project and ids of each query."""

    def __init__(self, repre_ids_by_project):
        self.calls = []
        self.repre_ids_by_project = repre_ids_by_project

    def get_representations(
        self, project_name, representation_ids=None, version_ids=None,
        fields=None
    ):
        self.calls.append(
            ("representations", project_name,
             set(representation_ids or version_ids)))
        for repre_id in self.repre_ids_by_project.get(project_name, []):
            version_id = "version_" + repre_id
            if representation_ids and repre_id not in representation_ids:
                continue
            if version_ids and version_id not in version_ids:
                continue
            yield {
                "id": repre_id,
                "versionId": version_id,
                "name": "abc",
                "context": {"ext": "abc"},
            }

    def get_versions(self, project_name, version_ids, fields=None):
        self.calls.append(("versions", project_name, set(version_ids)))
        for repre_id in self.repre_ids_by_project.get(project_name, []):
            version_id = "version_" + repre_id
            if version_id in version_ids:
                yield {"id": version_id, "productId": "product_" + repre_id}

    def get_products(self, project_name, product_ids):
        self.calls.append(("products", project_name, set(product_ids)))
        for repre_id in self.repre_ids_by_project.get(project_name, []):
            product_id = "product_" + repre_id
            if product_id in product_ids:
                yield {"id": product_id, "productBaseType": "model"}


class FakeInstance:
    def __init__(self, name, data, context_data):
        self.name = name
        self.data = data
        self.context = types.SimpleNamespace(data=context_data)


def create_container(namespace, repre_id, project_name):
    """Create a loaded-like container with a root group and return the root.

    A `project_name` of None creates a container without that attribute,
    like containers loaded before it was stored.
    """
    cmds.namespace(add=namespace)
    cube = cmds.polyCube(name=f"{namespace}:cube")[0]
    root = cmds.group(cube, name=f"{namespace}:root", world=True)
    container = containerise(
        name="model",
        namespace=namespace,
        nodes=[root],
        context={
            "representation": {"id": repre_id},
            "project": {"name": project_name or CURRENT_PROJECT},
        },
        loader="ReferenceLoader",
    )
    if project_name is None:
        cmds.deleteAttr(f"{container}.project_name")
    return cmds.ls(root, long=True)[0]


@requires_ayon
class TestExtractLayoutProjects(unittest.TestCase):

    def setUp(self):
        cmds.file(new=True, force=True)
        self.staging_dir = tempfile.mkdtemp(prefix="test_layout_projects_")
        self.addCleanup(shutil.rmtree, self.staging_dir)

    def test_elements_store_their_project(self):
        library_repre = "a" * 32
        current_repre = "b" * 32
        legacy_repre = "c" * 32
        roots = [
            create_container("lib_01_", library_repre, LIBRARY_PROJECT),
            create_container("cur_01_", current_repre, CURRENT_PROJECT),
            create_container("old_01_", legacy_repre, None),
        ]
        server = FakeServer({
            LIBRARY_PROJECT: [library_repre],
            CURRENT_PROJECT: [current_repre, legacy_repre],
        })
        instance = FakeInstance(
            "layoutMain",
            {"setMembers": roots, "sampleAtPlayhead": True},
            {"projectName": CURRENT_PROJECT},
        )
        plugin = extract_layout.ExtractLayout()
        plugin.staging_dir = lambda _instance: self.staging_dir
        host = types.SimpleNamespace(get_containers=ls)
        with mock.patch.object(extract_layout, "ayon_api", server), \
                mock.patch.object(extract_layout, "registered_host",
                                  return_value=host):
            plugin.process(instance)

        repre = instance.data["representations"][0]
        with open(os.path.join(repre["stagingDir"], repre["files"])) as f:
            elements = json.load(f)
        project_by_repre = {
            element["representation"]: element["project_name"]
            for element in elements
        }
        self.assertEqual(project_by_repre, {
            library_repre: LIBRARY_PROJECT,
            current_repre: CURRENT_PROJECT,
            legacy_repre: CURRENT_PROJECT,
        })

        # One query per entity type per project
        self.assertEqual(len(server.calls), 6)
        repre_calls = {
            project_name: ids
            for entity_type, project_name, ids in server.calls
            if entity_type == "representations"
        }
        self.assertEqual(repre_calls, {
            LIBRARY_PROJECT: {library_repre},
            CURRENT_PROJECT: {current_repre, legacy_repre},
        })


@requires_ayon
class TestLayoutLoaderProjects(unittest.TestCase):

    def test_elements_resolve_in_their_project(self):
        library_repre = "a" * 32
        current_repre = "b" * 32
        legacy_repre = "c" * 32
        server = FakeServer({
            LIBRARY_PROJECT: [library_repre],
            CURRENT_PROJECT: [current_repre, legacy_repre],
        })
        data = [
            {"version": "version_" + library_repre,
             "project_name": LIBRARY_PROJECT},
            {"version": "version_" + current_repre,
             "project_name": CURRENT_PROJECT},
            {"version": "version_" + legacy_repre},
            {"instance_name": "no_version"},
        ]

        def get_representation_contexts(project_name, repre_entities):
            return {
                repre["id"]: {
                    "project": {"name": project_name},
                    "version": {"id": repre["versionId"]},
                    "representation": repre,
                }
                for repre in repre_entities
            }

        loader = load_layout.LayoutLoader()
        with mock.patch.object(load_layout, "ayon_api", server), \
                mock.patch.object(load_layout, "get_representation_contexts",
                                  get_representation_contexts):
            result = loader._get_repre_contexts_by_version_id(
                data, {"project": {"name": CURRENT_PROJECT}}
            )

        project_by_version = {
            version_id: [c["project"]["name"] for c in contexts]
            for version_id, contexts in result.items()
        }
        self.assertEqual(project_by_version, {
            "version_" + library_repre: [LIBRARY_PROJECT],
            "version_" + current_repre: [CURRENT_PROJECT],
            "version_" + legacy_repre: [CURRENT_PROJECT],
        })
        self.assertEqual(len(server.calls), 2)


if __name__ == "__main__":
    result = unittest.main(argv=[sys.argv[0], "-v"], exit=False).result
    if IS_STANDALONE:
        exit_code = 0 if result.wasSuccessful() else 1
        maya.standalone.uninitialize()
        os._exit(exit_code)
