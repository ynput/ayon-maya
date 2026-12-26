import ayon_api
import ayon_maya.api.action
from ayon_core.pipeline.publish import (
    PublishValidationError,
    ValidatePipelineOrder,
)
from ayon_maya.api import lib
from ayon_maya.api import plugin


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
               ayon_maya.api.action.GenerateUUIDsOnInvalidAction]

    def process(self, instance):
        invalid = self.get_invalid(instance)
        if invalid:
            raise PublishValidationError(
                "Found folder ids which are not related to "
                "current project in instance: `{}`".format(instance.name))

    @classmethod
    def get_invalid(cls, instance):

        nodes = instance[:]
        if not nodes:
            return

        # Get all id required nodes
        id_required_nodes = lib.get_id_required_nodes(referenced_nodes=False,
                                                      nodes=nodes)
        if not id_required_nodes:
            return

        folder_id_by_node = cls.get_folder_id_by_node(id_required_nodes)

        # check ids against database ids
        existing_folder_ids = cls.get_existing_folder_ids(
            instance.context, set(folder_id_by_node.values())
        )

        invalid = []
        for node, folder_id in folder_id_by_node.items():
            if folder_id not in existing_folder_ids:
                cls.log.error("`%s` has unassociated folder id" % node)
                invalid.append(node)

        return invalid

    @staticmethod
    def get_folder_id_by_node(nodes):
        """Return the folder id stored in the `cbId` of each node.

        Nodes without id are ignored, those are validated elsewhere.

        Arguments:
            nodes (Iterable[str]): Node names.

        Returns:
            dict[str, str]: Folder id by node name.

        """
        folder_id_by_node = {}
        for node in nodes:
            cb_id = lib.get_id(node)
            if cb_id:
                folder_id_by_node[node] = cb_id.split(":", 1)[0]
        return folder_id_by_node

    @classmethod
    def get_existing_folder_ids(cls, context, folder_ids):
        """Return the folder ids that exist in the current project.

        Arguments:
            context (pyblish.api.Context): The publish context.
            folder_ids (set[str]): Folder ids to check.

        Returns:
            set[str]: Checked folder ids that exist in the current project.

        """
        checked, existing = context.data.setdefault(
            "__cache_checked_folder_ids", (set(), set())
        )
        if folder_ids <= checked:
            return existing

        # Check the ids of all instances together, to query the database
        # once instead of per instance
        nodes = {node for instance in context for node in instance}
        id_required_nodes = lib.get_id_required_nodes(referenced_nodes=False,
                                                      nodes=list(nodes))
        folder_ids = folder_ids.union(
            cls.get_folder_id_by_node(id_required_nodes).values()
        ) - checked
        checked.update(folder_ids)

        # The query fails on ids that are not a valid UUID, like legacy
        # OpenPype ids. Those never exist in the project.
        folder_ids = {
            folder_id for folder_id in folder_ids
            if lib.is_valid_uuid(folder_id)
        }
        if folder_ids:
            existing.update(
                folder_entity["id"]
                for folder_entity in ayon_api.get_folders(
                    context.data["projectName"],
                    folder_ids=folder_ids,
                    fields={"id"}
                )
            )
        return existing
