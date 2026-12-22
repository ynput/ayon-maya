# -*- coding: utf-8 -*-
"""Creator for Unreal Skeletal Meshes."""
import inspect

from ayon_maya.api import plugin, lib
from ayon_core.lib import (
    BoolDef,
    TextDef
)

from maya import cmds  # noqa


class CreateUnrealSkeletalMesh(plugin.MayaCreator):
    """Unreal Static Meshes with collisions."""

    identifier = "io.openpype.creators.maya.unrealskeletalmesh"
    label = "Unreal - Skeletal Mesh"
    product_base_type = "skeletalMesh"
    product_type = product_base_type
    icon = "thumbs-up"
    description = "Skinned mesh with joints for Unreal Engine."
    detailed_description = inspect.cleandoc("""
        ### Unreal - Skeletal Mesh

        Publishes skinned geometry with its joints for Unreal Engine.

        On creation the selected nodes are sorted into `joints_SET` and
        `geometry_SET`, based on the joint hints in the project settings.
    """)

    # Defined in settings
    joint_hints = set()

    def create(self, product_name, instance_data, pre_create_data):

        with lib.undo_chunk():
            instance = super(CreateUnrealSkeletalMesh, self).create(
                product_name, instance_data, pre_create_data)
            instance_node = instance.get("instance_node")

            # We reorganize the geometry that was originally added into the
            # set into either 'joints_SET' or 'geometry_SET' based on the
            # joint_hints from project settings
            members = cmds.sets(instance_node, query=True) or []
            cmds.sets(clear=instance_node)

            geometry_set = cmds.sets(name="geometry_SET", empty=True)
            joints_set = cmds.sets(name="joints_SET", empty=True)

            cmds.sets([geometry_set, joints_set], forceElement=instance_node)

            for node in members:
                if node in self.joint_hints:
                    cmds.sets(node, forceElement=joints_set)
                else:
                    cmds.sets(node, forceElement=geometry_set)

    def get_instance_attr_defs(self):

        defs = lib.collect_animation_defs()

        defs.extend([
            BoolDef("renderableOnly",
                    label="Renderable Only",
                    tooltip="Only export renderable visible shapes",
                    default=False),
            BoolDef("visibleOnly",
                    label="Visible Only",
                    tooltip="Only export dag objects visible during "
                            "frame range",
                    default=False),
            BoolDef("includeParentHierarchy",
                    label="Include Parent Hierarchy",
                    tooltip="Whether to include parent hierarchy of nodes in "
                            "the publish instance",
                    default=False),
            BoolDef("worldSpace",
                    label="World-Space Export",
                    default=True),
            BoolDef("refresh",
                    label="Refresh viewport during export",
                    default=False),
            TextDef("attr",
                    label="Custom Attributes",
                    default="",
                    placeholder="attr1; attr2"),
            TextDef("attrPrefix",
                    label="Custom Attributes Prefix",
                    placeholder="prefix1; prefix2")
        ])

        return defs
