from collections import defaultdict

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
        id_required_nodes = lib.get_id_required_nodes(referenced_nodes=False,
                                                      nodes=instance[:])
        nodes_by_folder_id = defaultdict(list)
        for node in id_required_nodes:
            cb_id = lib.get_id(node)
            # Ignore nodes without id, those are validated elsewhere
            if cb_id:
                nodes_by_folder_id[cb_id.split(":", 1)[0]].append(node)

        folder_ids_exist = cls.get_folder_ids_exist(
            instance.context, set(nodes_by_folder_id)
        )
        invalid = []
        for folder_id, nodes in nodes_by_folder_id.items():
            if folder_ids_exist[folder_id]:
                continue
            for node in nodes:
                cls.log.error("`%s` has unassociated folder id" % node)
                invalid.append(node)

        return invalid

    @classmethod
    def get_folder_ids_exist(cls, context, folder_ids):
        """Return whether the folder ids exist in the current project.

        The result is cached in the context, so that only the folder ids not
        used by a previous instance are queried.

        Arguments:
            context (pyblish.api.Context): The publish context.
            folder_ids (set[str]): Folder ids to check.

        Returns:
            dict[str, bool]: Whether the folder exists by folder id. This may
                include more than the given folder ids.

        """
        exists = context.data.setdefault("__cache_folder_ids_exist", {})
        new_folder_ids = folder_ids.difference(exists)
        exists.update(dict.fromkeys(new_folder_ids, False))

        # The query fails on ids that are not a valid UUID, like legacy
        # OpenPype ids. Those never exist in the project.
        for folder_entity in ayon_api.get_folders(
            context.data["projectName"],
            folder_ids=set(filter(lib.is_valid_uuid, new_folder_ids)),
            fields={"id"}
        ):
            exists[folder_entity["id"]] = True
        return exists
