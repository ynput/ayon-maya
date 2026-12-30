import inspect

import ayon_api
from maya import cmds  # noqa: F401

from ayon_maya.api import plugin
from ayon_core.lib import EnumDef, TextDef
from ayon_core.pipeline import Creator
from ayon_core.pipeline.create import CreatorError


class CreateMultishotLayout(plugin.MayaCreator):
    """Create a multi-shot layout in the Maya scene.

    This creator will create a Camera Sequencer in the Maya scene based on
    the shots found under the specified folder. The shots will be added to
    the sequencer in the order of their clipIn and clipOut values. For each
    shot a Layout will be created.

    """
    identifier = "io.openpype.creators.maya.multishotlayout"
    label = "Multi-shot Layout"
    product_base_type = "layout"
    product_type = product_base_type
    icon = "project-diagram"
    description = "A Camera Sequencer shot and Layout for each shot folder."
    detailed_description = inspect.cleandoc("""
        ### Multi-shot Layout

        Builds a Camera Sequencer edit from the shots in AYON and creates a
        Layout instance for each shot.

        Pick the **Shot Parent Folder** whose child shot folders to use.
        Each shot is added to the sequencer at its `clipIn` and `clipOut`
        range, and its Layout instance is created for the **Associated
        Task Name**.
    """)

    def get_pre_create_attr_defs(self):
        # Present artist with a list of parents of the current context
        # to choose from. This will be used to get the shots under the
        # selected folder to create the Camera Sequencer.
        current_folder = self.create_context.get_current_folder_entity()
        current_folder_path = ""
        current_path_parts = []
        if current_folder:
            current_folder_path = current_folder["path"]
            current_path_parts = current_folder_path.strip("/").split("/")

        # populate the list with parents of the current folder
        # this will create menu items like:
        # [
        #   {
        #       "value": "",
        #       "label": "project (shots directly under the project)"
        #   }, {
        #       "value": "/shots", "label": "shots"
        #   }, {
        #       "value": "/shots/shot_01", "label": "shot_01 (current)"
        #   }
        # ]

        # add the project as the first item
        items_with_label = [
            {
                "label": f"{self.project_name} "
                         "(shots directly under the project)",
                "value": ""
            }
        ]

        # go through the current folder path and add each part to the list,
        # but mark the current folder.
        for part_idx, part in enumerate(current_path_parts):
            value = "/" + "/".join(current_path_parts[:part_idx + 1])
            label = part
            if value == current_folder_path:
                label = f"{label} (current)"

            items_with_label.append({"label": label, "value": value})

        return [
            EnumDef("shotParent",
                    default=current_folder_path,
                    label="Shot Parent Folder",
                    items=items_with_label,
                    ),
            TextDef("taskName",
                    label="Associated Task Name",
                    tooltip=("Task name to be associated "
                             "with the created Layout"),
                    default="layout"),
        ]

    def create(self, product_name, instance_data, pre_create_data):
        shots = self.get_related_shots(
            folder_path=pre_create_data["shotParent"]
        )
        if not shots:
            # There are no shot folders under the specified folder.
            # We are raising an error here but in the future we might
            # want to create a new shot folders by publishing the layouts
            # and shot defined in the sequencer. Sort of editorial publish
            # in side of Maya.
            raise CreatorError((
                "No shots found under the specified "
                f"folder: {pre_create_data['shotParent']}."))

        # Get layout creator
        layout_creator_id = "io.openpype.creators.maya.layout"
        layout_creator: Creator = self.create_context.creators.get(
            layout_creator_id)
        if not layout_creator:
            raise CreatorError(
                f"Creator {layout_creator_id} not found.")

        # Query through the create context so the entities are cached for
        # the created layout instances as well.
        task_name = pre_create_data["taskName"]
        folder_entities_by_path = self.create_context.get_folder_entities(
            shot["path"] for shot in shots
        )
        task_entities_by_folder_path = {}
        if task_name:
            task_entities_by_folder_path = (
                self.create_context.get_task_entities(
                    {shot["path"]: {task_name} for shot in shots}
                )
            )

        for shot in shots:
            # get task for shot
            folder_path = shot["path"]
            folder_entity = folder_entities_by_path[folder_path]
            layout_task_entity = task_entities_by_folder_path.get(
                folder_path, {}).get(task_name)
            layout_task_name = None
            if layout_task_entity:
                layout_task_name = layout_task_entity["name"]

            # we are setting shot name to be displayed in the sequencer to
            # `shot name (shot label)` if the label is set, otherwise just
            # `shot name`. So far, labels are used only when the name is set
            # with characters that are not allowed in the shot name.
            shot_name = shot['name']
            if shot["label"] and shot["label"] != shot_name:
                shot_name += f" ({shot['label']})"

            cmds.shot(sequenceStartTime=shot["attrib"]["clipIn"],
                      sequenceEndTime=shot["attrib"]["clipOut"],
                      shotName=shot_name)

            # Create layout instance by the layout creator

            instance_data = {
                "folderPath": shot["path"],
                "variant": layout_creator.get_default_variant()
            }
            if layout_task_name:
                instance_data["task"] = layout_task_name

            layout_creator.create(
                product_name=layout_creator.get_product_name(
                    self.project_name,
                    folder_entity,
                    layout_task_entity,
                    layout_creator.get_default_variant(),
                ),
                instance_data=instance_data,
                pre_create_data=pre_create_data
            )

    def get_related_shots(self, folder_path: str):
        """Get all shots related to the current folder.

        Get all folders of type Shot under specified folder.

        Args:
            folder_path (str): Path of the folder.

        Returns:
            list: List of dicts with folder data.

        """
        # if folder_path is empty, project is selected as a root
        # and its name is used as a parent id
        parent_id = self.project_name
        if folder_path:
            # The folder entity is cached on the create context
            parent_folder = self.create_context.get_folder_entity(folder_path)
            if not parent_folder:
                raise CreatorError(f"Folder not found: {folder_path}")
            parent_id = parent_folder["id"]

        # get all child folders of the current one
        return list(ayon_api.get_folders(
            project_name=self.project_name,
            parent_ids=[parent_id],
            active=True,
            fields={
                "attrib.clipIn", "attrib.clipOut",
                "attrib.frameStart", "attrib.frameEnd",
                "name", "label", "path", "folderType", "id"
            }
        ))
