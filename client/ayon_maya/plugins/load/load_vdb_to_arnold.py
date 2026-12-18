"""Load OpenVDB for Arnold in aiVolume."""
import os

from ayon_core.settings import get_project_settings
from ayon_maya.api import plugin
from ayon_maya.api.plugin import get_load_color_for_product_base_type
from ayon_maya.api.lib import set_attribute


class LoadVDBtoArnold(plugin.Loader):
    """Load OpenVDB for Arnold in aiVolume"""

    product_base_types = {"vdbcache"}
    product_types = product_base_types
    representations = {"*"}
    extensions = {"vdb"}

    label = "Load VDB to Arnold"
    icon = "cloud"
    color = "orange"

    def load(self, context, name, namespace, data):

        from ayon_maya.api.lib import unique_namespace
        from ayon_maya.api.pipeline import containerise
        from maya import cmds

        # Check if the plugin for arnold is available on the pc
        try:
            cmds.loadPlugin("mtoa", quiet=True)
        except Exception as exc:
            self.log.error("Encountered exception:\n%s" % exc)
            return

        folder_name = context["folder"]["name"]
        namespace = namespace or unique_namespace(
            folder_name + "_",
            prefix="_" if folder_name[0].isdigit() else "",
            suffix="_",
        )

        # Root group
        label = "{}:{}".format(namespace, name)
        root = cmds.group(name=label, empty=True)

        project_name = context["project"]["name"]

        product_entity = context["product"]
        product_base_type = product_entity.get("productBaseType")
        if not product_base_type:
            product_base_type = product_entity["productType"]

        settings = get_project_settings(project_name)
        color = get_load_color_for_product_base_type(
            product_base_type, settings
        )
        if color is not None:
            red, green, blue = color
            cmds.setAttr(root + ".useOutlinerColor", 1)
            cmds.setAttr(root + ".outlinerColor", red, green, blue)

        # Create VRayVolumeGrid
        grid_node = cmds.createNode("aiVolume",
                                    name="{}Shape".format(root),
                                    parent=root)

        path = self.filepath_from_context(context)
        self._set_path(grid_node,
                       path=path,
                       repre_entity=context["representation"])
        self._set_velocity_fps(grid_node, context["version"])

        # Lock the shape node so the user can't delete the transform/shape
        # as if it was referenced
        cmds.lockNode(grid_node, lock=True)

        nodes = [root, grid_node]
        self[:] = nodes

        return containerise(
            name=name,
            namespace=namespace,
            nodes=nodes,
            context=context,
            loader=self.__class__.__name__)

    def update(self, container, context):

        from maya import cmds

        repre_entity = context["representation"]

        path = self.filepath_from_context(context)

        # Find VRayVolumeGrid
        members = cmds.sets(container['objectName'], query=True)
        grid_nodes = cmds.ls(members, type="aiVolume", long=True)
        assert len(grid_nodes) == 1, "This is a bug"

        # Update the VRayVolumeGrid
        self._set_path(grid_nodes[0], path=path, repre_entity=repre_entity)
        self._set_velocity_fps(grid_nodes[0], context["version"])

        # Update container representation
        for key, value in [
            ("representation", repre_entity["id"]),
            ("project_name", context["project"]["name"]),
        ]:
            set_attribute(key, value, container["objectName"])

    def switch(self, container, context):
        self.update(container, context)

    def remove(self, container):

        from maya import cmds

        # Get all members of the AYON container, ensure they are unlocked
        # and delete everything
        members = cmds.sets(container['objectName'], query=True)
        cmds.lockNode(members, lock=False)
        cmds.delete([container['objectName']] + members)

        # Clean up the namespace
        try:
            cmds.namespace(removeNamespace=container['namespace'],
                           deleteNamespaceContent=True)
        except RuntimeError:
            pass

    @staticmethod
    def _set_path(grid_node,
                  path,
                  repre_entity):
        """Apply the settings for the VDB path to the aiVolume node"""
        from maya import cmds

        if not os.path.exists(path):
            raise RuntimeError("Path does not exist: %s" % path)

        is_sequence = "frame" in repre_entity["context"]
        cmds.setAttr(grid_node + ".useFrameExtension", is_sequence)

        # Set file path
        cmds.setAttr(grid_node + ".filename", path, type="string")

    @staticmethod
    def _set_velocity_fps(grid_node, version_entity):
        """Set aiVolume velocity fps to the fps of the published version,
        or to the scene fps if the version has no fps."""
        from maya import cmds, mel

        fps = (
            version_entity["attrib"].get("fps")
            or mel.eval("currentTimeUnitToFPS()")
        )
        cmds.setAttr(grid_node + ".velocityFps", float(fps))
