import inspect

from maya import cmds

from ayon_maya.api import (
    lib,
    plugin
)


class CreateYetiRig(plugin.MayaCreator):
    """Output for procedural plugin nodes ( Yeti / XGen / etc)"""

    identifier = "io.openpype.creators.maya.yetirig"
    label = "Yeti Rig"
    product_base_type = "yetiRig"
    product_type = product_base_type
    icon = "usb"
    description = "Yeti setup to re-apply on animated geometry."
    detailed_description = inspect.cleandoc("""
        ### Yeti Rig

        Publishes a Yeti setup so it can be applied to animated geometry,
        for example to the pointcache of an animated character.

        Add the `pgYetiMaya` nodes to the instance, and add the meshes the
        fur grows on to the `input_SET`. When loaded, those inputs are
        connected to the matching meshes in the scene.
    """)

    def create(self, product_name, instance_data, pre_create_data):

        with lib.undo_chunk():
            instance = super(CreateYetiRig, self).create(product_name,
                                                         instance_data,
                                                         pre_create_data)
            instance_node = instance.get("instance_node")

            self.log.info("Creating Rig instance set up ...")
            input_meshes = cmds.sets(name=f"{product_name}_input_SET", empty=True)
            cmds.sets(input_meshes, forceElement=instance_node)
