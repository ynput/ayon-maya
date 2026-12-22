import inspect

from maya import cmds

from ayon_maya.api import plugin


class CreateRig(plugin.MayaCreator):
    """Artist-friendly rig with controls to direct motion"""

    identifier = "io.openpype.creators.maya.rig"
    label = "Rig"
    product_base_type = "rig"
    product_type = product_base_type
    icon = "wheelchair"
    description = "Animation rig with controls and output geometry."
    detailed_description = inspect.cleandoc("""
        ### Rig

        Publishes a rig that animators can load and animate. The instance
        comes with these sets:

        - `controls_SET`: the controls animators may key.
        - `out_SET`: the geometry to cache when animation is published.
        - `skeletonAnim_SET`: optional, the joints to export as FBX
          animation.
        - `skeletonMesh_SET`: optional, the skinned meshes to export as an
          FBX skeletal mesh.

        Loading the rig creates an Animation instance for it automatically,
        which caches the geometry in `out_SET`.
    """)

    # Publish a USD layer that embeds the rig as Maya reference, to
    # contribute the rig to the USD asset.
    usd_contribution = False

    def get_publish_families(self):
        if self.usd_contribution:
            return ["usd"]
        return []

    def create(self, product_name, instance_data, pre_create_data):

        instance = super(CreateRig, self).create(product_name,
                                                 instance_data,
                                                 pre_create_data)

        instance_node = instance.get("instance_node")

        self.log.info("Creating Rig instance set up ...")
        # TODO：change name (_controls_SET -> _rigs_SET)
        controls = cmds.sets(name=product_name + "_controls_SET", empty=True)
        # TODO：change name (_out_SET -> _geo_SET)
        pointcache = cmds.sets(name=product_name + "_out_SET", empty=True)
        skeleton = cmds.sets(
            name=product_name + "_skeletonAnim_SET", empty=True)
        skeleton_mesh = cmds.sets(
            name=product_name + "_skeletonMesh_SET", empty=True)
        cmds.sets([controls, pointcache,
                   skeleton, skeleton_mesh], forceElement=instance_node)
