# -*- coding: utf-8 -*-
"""Create instance of vrayscene."""

from ayon_maya.api import (
    lib_rendersettings,
    plugin
)
from ayon_core.pipeline import CreatorError
from ayon_core.lib import BoolDef


class CreateVRayScene(plugin.RenderlayerCreator):
    """Create Vray Scene."""

    identifier = "io.openpype.creators.maya.vrayscene"

    product_base_type = "vrayscene"
    product_type = product_base_type
    label = "VRay Scene"
    icon = "cubes"
    description = "V-Ray scene (.vrscene) export per render layer."

    render_settings = {}
    singleton_node_name = "vraysceneMain"

    def apply_settings(self, project_settings):
        super().apply_settings(project_settings)
        self.render_settings = project_settings["maya"]["render_settings"]

    def create(self, product_name, instance_data, pre_create_data):
        # Only allow a single render instance to exist
        if self._get_singleton_node():
            raise CreatorError("A Render instance already exists - only "
                               "one can be configured.")

        super(CreateVRayScene, self).create(product_name,
                                            instance_data,
                                            pre_create_data)

        # Apply default project render settings on create
        if self.render_settings.get("apply_render_settings"):
            lib_rendersettings.RenderSettings().set_default_renderer_settings()

    def get_instance_attr_defs(self):
        """Create instance settings."""

        return [
            BoolDef("vraySceneMultipleFiles",
                    label="V-Ray Scene Multiple Files",
                    default=False),
            BoolDef("exportOnFarm",
                    label="Export on farm",
                    default=False)
        ]
