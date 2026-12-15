from typing import List

import maya.cmds as cmds
from ayon_maya.api import lib, plugin


class OxRigLoader(plugin.ReferenceLoadPlugin):
    """This loader will load Ornatrix rig."""

    product_base_types = {"oxrig"}
    representations = {"*"}
    extensions = {"ma"}

    label = "Load Ornatrix Rig"
    order = -11
    icon = {"type": "awesome-font", "name": "code-fork", "color": "orange"}

    # From settings
    create_cache_instance_on_load = True

    def load_batch(self, items):
        with self.batch_scope():
            cmds.loadPlugin("Ornatrix", quiet=True)
            return super().load_batch(items)

    def process_reference(self, context, namespace, options):
        attach_to_root = options.get("attach_to_root", True)
        group_name = options["group_name"]

        # no group shall be created
        if not attach_to_root:
            group_name = namespace

        path = self.filepath_from_context(context)
        file_url = self.prepare_root_value(path, context.project_name)
        with lib.maintained_selection():
            nodes = cmds.file(
                file_url,
                namespace=namespace,
                reference=True,
                returnNewNodes=True,
                groupReference=attach_to_root,
                groupName=group_name
            )

        color = plugin.get_load_color_for_product_base_type(
            "oxrig", self.project_settings
        )
        if color is not None and attach_to_root:
            red, green, blue = color
            cmds.setAttr(group_name + ".useOutlinerColor", 1)
            cmds.setAttr(
                group_name + ".outlinerColor", red, green, blue
            )

        if self.create_cache_instance_on_load:
            self._create_ox_cache_instance(nodes, variant=namespace)

        return nodes

    def _create_ox_cache_instance(self, nodes: List[str], variant: str):
        """Create a ornatrixcache instance to publish the output.

        This is similar to how loading animation rig will automatically create
        an animation instance for publishing any loaded character rigs, but
        then for Ornatrix rigs.

        Args:
            nodes (List[str]): Nodes generated on load.
            variant (str): Variant for the ornatrix cache instance to create.

        """

        # Check of the nodes connect to the ornatrix-related nodes
        ox_node_types = (
            "HairFromGuidesNode", "GuidesFromMeshNode",
            "MeshFromStrandsNode", "SurfaceCombNode"
        )
        # Check of the nodes connect to the ornatrix-related nodes
        ox_nodes = cmds.ls(nodes, type=ox_node_types)
        assert ox_nodes, "No Ornatrix nodes in rig, this is a bug."

        ox_geo_nodes = cmds.ls(nodes, assemblies=True, long=True)

        self.log.info("Creating variant: {}".format(variant))

        creator_identifier = "io.ayon.creators.maya.oxcache"

        with lib.maintained_selection():
            cmds.select(ox_geo_nodes, noExpand=True)
            self.get_create_context().create(
                creator_identifier=creator_identifier,
                variant=variant,
                pre_create_data={"use_selection": True}
            )
