"""Tests for `ayon_maya.api.lib.get_id_required_nodes`.

WARNING: Each test creates a new scene (forcefully), discarding the current
scene. When run in an interactive Maya session with unsaved changes the tests
refuse to run.

`ayon_maya` and `ayon_core` must be importable: run it from Maya launched
via AYON, or with `mayapy` and the `client` folders of both addons (and their
dependencies) on `PYTHONPATH`. No AYON server connection is needed.

    mayapy tests/client/ayon_maya/api/test_lib_id_required_nodes.py

"""
import os
import sys
import tempfile
import unittest

import maya.standalone
from maya import cmds

IS_STANDALONE = not hasattr(cmds, "about")
if IS_STANDALONE:
    maya.standalone.initialize()

from ayon_maya.api import lib  # noqa: E402


def create_mesh(name, parent=None):
    """Return long names of the transform and shape of a new mesh."""
    transform = cmds.polyCube(name=name, constructionHistory=False)[0]
    if parent:
        transform = cmds.parent(transform, parent)[0]
    transform = cmds.ls(transform, long=True)[0]
    shape = cmds.listRelatives(transform, shapes=True, fullPath=True)[0]
    return transform, shape


def add_id(node, value):
    cmds.addAttr(node, longName="cbId", dataType="string")
    cmds.setAttr(node + ".cbId", value, type="string")


class TestGetIdRequiredNodes(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not IS_STANDALONE and cmds.file(query=True, modified=True):
            raise RuntimeError(
                "Current scene has unsaved changes. Save or discard them "
                "before running these tests, as they create new scenes.")

    def setUp(self):
        cmds.file(new=True, force=True)

    def assert_scene(self, expected, **kwargs):
        """Assert the result for the scene and for all its nodes explicitly"""
        expected = set(expected)
        self.assertEqual(lib.get_id_required_nodes(**kwargs), expected)
        nodes = cmds.ls(long=True)
        # Include all paths of instanced nodes
        nodes.extend(cmds.ls(dag=True, long=True, allPaths=True))
        self.assert_nodes(nodes, expected, **kwargs)

    def assert_nodes(self, nodes, expected, **kwargs):
        self.assertEqual(
            lib.get_id_required_nodes(nodes=nodes, **kwargs), set(expected))

    def test_node_types(self):
        group = cmds.group(empty=True, name="group")
        mesh = create_mesh("mesh", parent=group)
        curve = cmds.circle(constructionHistory=False)[0]
        surface = cmds.nurbsPlane(constructionHistory=False)[0]
        file_node = cmds.shadingNode("file", asTexture=True)
        object_set = cmds.sets(empty=True)
        shading_engine = cmds.sets(
            empty=True, renderable=True, noSurfaceShader=True)
        # These do not require an id
        cmds.camera()
        cmds.spaceLocator()
        cmds.createNode("geoConnectable")
        cmds.shadingNode("lambert", asShader=True)

        self.assert_scene([
            *mesh,
            *cmds.ls(curve, surface, dag=True, long=True),
            file_node,
            object_set,
            shading_engine,
        ])

    def test_intermediate_shapes(self):
        _, shape = create_mesh("onlyIntermediate")
        cmds.setAttr(shape + ".intermediateObject", True)

        transform, shape = create_mesh("intermediateAndCurve")
        cmds.setAttr(shape + ".intermediateObject", True)
        curve = cmds.circle(constructionHistory=False)[0]
        curve_shape = cmds.parent(
            cmds.listRelatives(curve, shapes=True, fullPath=True),
            transform, shape=True, relative=True)
        cmds.delete(curve)

        self.assert_scene([transform, *cmds.ls(curve_shape, long=True)])

    def test_locked_nodes(self):
        transform, locked_shape = create_mesh("lockedShape")
        locked_transform, shape = create_mesh("lockedTransform")
        cmds.lockNode([locked_shape, locked_transform], lock=True)

        # The transform of a locked shape is still included
        self.assert_scene([transform, shape])

    def test_existing_ids(self):
        with_id = create_mesh("withId")
        for node in with_id:
            add_id(node, "folder:id")

        without_id = [*create_mesh("withoutId")]
        for node in create_mesh("emptyId"):
            add_id(node, "")
            without_id.append(node)
        for node in create_mesh("noStringId"):
            cmds.addAttr(node, longName="cbId", attributeType="double")
            without_id.append(node)

        self.assert_scene([*with_id, *without_id])
        self.assert_scene(without_id, existing_ids=False)

    def test_referenced_nodes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "reference.ma")
            create_mesh("mesh")
            cmds.file(rename=path)
            cmds.file(save=True, type="mayaAscii")

            cmds.file(new=True, force=True)
            cmds.file(path, reference=True, namespace="ref")
            local = create_mesh("local")

            self.assert_scene(local)
            self.assert_scene(
                [*local, "|ref:mesh", "|ref:mesh|ref:meshShape"],
                referenced_nodes=True)

    def test_instanced_nodes(self):
        group = cmds.group(empty=True, name="a")
        create_mesh("mesh", parent=group)
        cmds.instance(group, name="b")

        self.assert_scene([
            "|a|mesh", "|a|mesh|meshShape", "|b|mesh", "|b|mesh|meshShape"
        ])
        # Only the given path of the instanced node
        self.assert_nodes(["|b", "|b|mesh"], ["|b|mesh"])

    def test_given_nodes(self):
        transform, shape = create_mesh("mesh")
        create_mesh("other")

        self.assert_nodes([], [])
        self.assert_nodes([transform], [transform])
        self.assert_nodes([shape], [shape])
        self.assert_nodes(["mesh", "meshShape"], [transform, shape])

        # Components, attributes and nodes that do not exist are ignored
        self.assert_nodes(
            [transform, shape + ".f[0]", shape + ".outMesh", "|missing"],
            [transform])

    def test_given_nodes_in_hierarchy(self):
        root = "|root"
        cmds.group(empty=True, name="root")
        meshes = [create_mesh(name, parent=root) for name in "abc"]
        curve = cmds.circle(constructionHistory=False)[0]

        # Siblings and nodes of which the parent is not given
        self.assert_nodes([root, *meshes[1]], meshes[1])
        self.assert_nodes(
            [root, *meshes[0], meshes[1][0], meshes[2][1], "|" + curve],
            [*meshes[0], meshes[1][0], meshes[2][1], "|" + curve])

    def test_given_nodes_without_unique_name(self):
        transforms = [
            create_mesh("mesh", parent=cmds.group(empty=True, name=name))[0]
            for name in ("a", "b")
        ]
        self.assert_nodes(["mesh"], transforms)

    def test_turtle_bake_layer(self):
        try:
            cmds.loadPlugin("Turtle", quiet=True)
        except RuntimeError:
            self.skipTest("Turtle is not available")
        cmds.createNode("ilrBakeLayer")

        self.assert_scene([])


if __name__ == "__main__":
    result = unittest.main(exit=False, verbosity=2).result
    if IS_STANDALONE:
        maya.standalone.uninitialize()
        sys.exit(not result.wasSuccessful())
