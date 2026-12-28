from ayon_core.pipeline.publish import (
    ValidatePipelineOrder,
    PublishXmlValidationError
)
from maya import cmds

import ayon_maya.api.action
from ayon_maya.api import lib
from ayon_maya.api import plugin

CACHE_KEY = "__cache_nodes_without_id"


class SelectNodesWithoutIdAction(ayon_maya.api.action.SelectInvalidAction):

    def process(self, context, plugin):
        # Ids may have changed since validating, e.g. by another repair
        context.data.pop(CACHE_KEY, None)
        super().process(context, plugin)


class GenerateMissingIdsAction(
    ayon_maya.api.action.GenerateUUIDsOnInvalidAction
):

    def process(self, context, plugin):
        # Ids may have changed since validating, e.g. by another repair
        context.data.pop(CACHE_KEY, None)
        super().process(context, plugin)

    def _update_id_attribute(self, instance, nodes):
        super()._update_id_attribute(instance, nodes)
        # Avoid regenerating again for other instances with the same nodes
        ValidateNodeIDs.get_invalid_nodes(
            instance.context
        ).difference_update(nodes)


class ValidateNodeIDs(plugin.CbIdValidatorMixin,
                      plugin.MayaInstancePlugin):
    """Validate nodes have a Colorbleed Id.

    When IDs are missing from nodes *save your scene* and they should be
    automatically generated because IDs are created on non-referenced nodes
    in Maya upon scene save.

    """

    order = ValidatePipelineOrder
    label = 'Instance Nodes Have ID'
    families = [
        "model",
        "look",
        "rig",
        "pointcache",
        "animation",
        "yetiRig",
    ]

    actions = [SelectNodesWithoutIdAction, GenerateMissingIdsAction]

    def process(self, instance):
        """Process all meshes"""

        # Ensure all nodes have a cbId
        invalid = self.get_invalid(instance)
        if invalid:
            names = "\n".join(
                "- {}".format(node) for node in sorted(invalid)
            )
            message = "Nodes found without IDs:\n{}".format(names)
            if any(
                cmds.referenceQuery(node, isNodeReferenced=True)
                for node in invalid
            ):
                message += (
                    "\n\nReferenced nodes can't get IDs in this scene, "
                    "also not with 'Regenerate UUIDs'. Import the "
                    "reference instead."
                )
            raise PublishXmlValidationError(plugin=self, message=message)

    @classmethod
    def get_invalid(cls, instance):
        """Return the member nodes that are invalid"""
        return list(
            cls.get_invalid_nodes(instance.context).intersection(instance)
        )

    @classmethod
    def get_invalid_nodes(cls, context):
        """Return the member nodes of all instances that are invalid.

        This iterates the whole scene, so the result is cached to do so once
        per publish instead of per instance.

        Arguments:
            context (pyblish.api.Context): The publish context.

        Returns:
            set[str]: Long names of the nodes without id.

        """
        if CACHE_KEY not in context.data:
            members = {node for instance in context for node in instance}
            # We do want to check the referenced nodes as it might be
            # part of the end product.
            context.data[CACHE_KEY] = lib.get_id_required_nodes(
                referenced_nodes=True,
                nodes=list(members),
                # Exclude those with already existing ids
                existing_ids=False
            )
        return context.data[CACHE_KEY]
