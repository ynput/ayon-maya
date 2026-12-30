import inspect

from ayon_maya.api import plugin
from ayon_core.pipeline import CreatorError


class CreateRenderSetup(plugin.MayaCreator):
    """Create rendersetup template json data"""

    identifier = "io.openpype.creators.maya.rendersetup"
    label = "Render Setup Preset"
    product_base_type = "rendersetup"
    product_type = product_base_type
    icon = "tablet"
    description = "Render Setup layers and overrides as a JSON preset."
    detailed_description = inspect.cleandoc("""
        ### Render Setup Preset

        Exports the scene's Render Setup layers, collections and overrides
        to a JSON preset, so they can be loaded into another scene.

        Only one Render Setup Preset instance is allowed per scene.
    """)

    def get_pre_create_attr_defs(self):
        # Do not show the "use_selection" setting from parent class
        return []

    def create(self, product_name, instance_data, pre_create_data):

        existing_instance = None
        for instance in self.create_context.instances:
            if instance.product_base_type == self.product_base_type:
                existing_instance = instance
                break

        if existing_instance:
            raise CreatorError("A RenderSetup instance already exists - only "
                               "one can be configured.")

        super(CreateRenderSetup, self).create(product_name,
                                              instance_data,
                                              pre_create_data)
