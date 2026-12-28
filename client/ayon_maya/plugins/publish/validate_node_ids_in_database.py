from collections import defaultdict

import ayon_api
import ayon_maya.api.action
from ayon_core.pipeline.publish import (
    PublishValidationError,
    ValidatePipelineOrder,
)
from ayon_maya.api import lib
from ayon_maya.api import plugin


class RegenerateInvalidFolderIdsAction(
    ayon_maya.api.action.GenerateUUIDsOnInvalidAction
):
    """Regenerate UUIDs and remove the nodes from the cached invalid nodes."""

    def _update_id_attribute(self, instance, nodes):
        super()._update_id_attribute(instance, nodes)
        ValidateNodeIdsInDatabase.get_invalid_nodes(
            instance.context
        ).difference_update(nodes)


class ValidateNodeIdsInDatabase(plugin.CbIdValidatorMixin,
                                plugin.MayaInstancePlugin):
    """Validate if the CB Id is related to an folder in the database

    All nodes with the `cbId` attribute will be validated to ensure that
    the loaded asset in the scene is related to the current project.

    Tip: If there is an asset which is being reused from a different project
    please ensure the asset is republished in the new project

    """

    order = ValidatePipelineOrder
    label = 'Node Ids in Database'
    families = ["*"]

    actions = [ayon_maya.api.action.SelectInvalidAction,
               RegenerateInvalidFolderIdsAction]

    def process(self, instance):
        invalid = self.get_invalid(instance)
        if invalid:
            raise PublishValidationError(
                "Found folder ids which are not related to "
                "current project in instance: `{}`".format(instance.name))

    @classmethod
    def get_invalid(cls, instance):
        invalid = list(
            cls.get_invalid_nodes(instance.context).intersection(instance)
        )
        for node in invalid:
            cls.log.error("`%s` has unassociated folder id" % node)
        return invalid

    @classmethod
    def get_invalid_nodes(cls, context):
        """Return the invalid nodes of all instances.

        Finding the id required nodes iterates the whole scene and checking
        the folder ids queries the server, so the result is cached to do both
        once per publish instead of per instance.

        Arguments:
            context (pyblish.api.Context): The publish context.

        Returns:
            set[str]: Nodes with a folder id that does not exist in the
                current project.

        """
        key = "__cache_nodes_with_invalid_folder_id"
        if key in context.data:
            return context.data[key]

        id_required_nodes = lib.get_id_required_nodes(referenced_nodes=False)
        nodes_by_folder_id = defaultdict(set)
        for node in id_required_nodes.intersection(
            node for instance in context for node in instance
        ):
            cb_id = lib.get_id(node)
            # Ignore nodes without id, those are validated elsewhere
            if cb_id:
                nodes_by_folder_id[cb_id.split(":", 1)[0]].add(node)

        # The query fails on ids that are not a valid UUID, like legacy
        # OpenPype ids. Those never exist in the project.
        folder_ids = {
            folder_id for folder_id in nodes_by_folder_id
            if lib.is_valid_uuid(folder_id)
        }
        for folder_entity in ayon_api.get_folders(
            context.data["projectName"],
            folder_ids=folder_ids,
            fields={"id"}
        ):
            nodes_by_folder_id.pop(folder_entity["id"], None)

        context.data[key] = set().union(*nodes_by_folder_id.values())
        return context.data[key]
