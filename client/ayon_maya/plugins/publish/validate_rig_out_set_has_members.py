import ayon_maya.api.action
from ayon_core.pipeline.publish import (
    OptionalPyblishPluginMixin,
    PublishValidationError,
    ValidateContentsOrder,
)
from ayon_maya.api import plugin
from maya import cmds


class ValidateRigOutSetHasMembers(plugin.MayaInstancePlugin,
                                  OptionalPyblishPluginMixin):
    """Validate the rig's out_SET has members.

    Animation publishes cache the members of the rig's out_SET, so a rig
    with an empty out_SET leads to empty animation publishes. A rig that
    only outputs joints through a filled skeletonAnim_SET may leave its
    out_SET empty.

    """

    order = ValidateContentsOrder
    families = ["rig"]
    label = "Rig Out Set Has Members"
    actions = [ayon_maya.api.action.SelectInvalidAction]
    optional = True

    @classmethod
    def get_invalid(cls, instance):
        rig_sets = instance.data.get("rig_sets", {})
        out_set = rig_sets.get("out_SET")
        if not out_set or cmds.sets(out_set, query=True):
            return []

        skeleton_set = rig_sets.get("skeletonAnim_SET")
        if skeleton_set and cmds.sets(skeleton_set, query=True):
            return []

        return [out_set]

    def process(self, instance):
        if not self.is_active(instance.data):
            return

        invalid = self.get_invalid(instance)
        if invalid:
            raise PublishValidationError(
                f"Rig out_SET '{invalid[0]}' is empty. Add the geometry "
                "that animators should publish from this rig to it.",
                title="Empty rig out_SET",
            )
