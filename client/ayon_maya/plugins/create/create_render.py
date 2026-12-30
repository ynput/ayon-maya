# -*- coding: utf-8 -*-
"""Create ``Render`` instance in Maya."""
import inspect
import typing
from typing import Optional, Any

from ayon_core.lib import (
    BoolDef,
    EnumDef,
    NumberDef,
)
from ayon_core.pipeline.create import get_product_name, ProductTypeItem
from ayon_maya.api import (
    lib_rendersettings,
    plugin
)

if typing.TYPE_CHECKING:
    from ayon_core.pipeline import CreatedInstance


class CreateRender(plugin.RenderlayerCreator):
    """Create and manages renderlayer product per renderLayer in workfile.

    This generates a single node in the scene which tells the Creator to if
    it exists collect Maya rendersetup renderlayers as individual instances.
    As such, triggering create doesn't actually create the instance node per
    layer but only the node which tells the Creator it may now collect
    the renderlayers.

    """

    identifier = "io.openpype.creators.maya.renderlayer"
    product_base_type = "renderlayer"  # this won't be integrated
    product_type = product_base_type
    label = "Render"
    icon = "eye"
    description = "Render the scene's render setup layers."
    detailed_description = inspect.cleandoc("""
        ### Render

        Enables publishing of renders for this scene. Every renderable
        Render Setup layer becomes its own render instance in the
        publisher; you do not create one per layer.

        Disable a layer's instance in the publisher, or make the layer
        non-renderable, to skip it. A layer needs exactly one renderable
        camera.

        The renders are submitted to the farm by default. Use **Render
        target** to render locally instead.
    """)

    singleton_node_name = "renderingMain"

    render_target = "farm"
    local = "batch_render"
    render_settings = {}

    def apply_settings(self, project_settings):
        super().apply_settings(project_settings)
        self.render_settings = project_settings["maya"]["render_settings"]
        self.render_target = self.render_settings.get(
            "render_target", self.render_target)
        self.local = self.render_settings.get("local", self.local)

    def get_product_type_items(self) -> list[ProductTypeItem]:
        if self.product_type_items:
            return self.product_type_items
        # Make sure there is one item with product type 'render'
        # - this is to avoid having product type being 'renderlayer'
        return [
            ProductTypeItem(product_type="render")
        ]

    def get_product_name(
        self,
        project_name: str,
        folder_entity: dict[str, Any],
        task_entity: Optional[dict[str, Any]],
        variant: str,
        host_name: Optional[str] = None,
        instance: Optional["CreatedInstance"] = None,
        project_entity: Optional[dict[str, Any]] = None,
        product_type: Optional[str] = None,
    ) -> str:
        if host_name is None:
            host_name = self.create_context.host_name

        if product_type in (None, self.product_base_type):
            product_type = "render"

        return get_product_name(
            project_name=project_name,
            folder_entity=folder_entity,
            task_entity=task_entity,
            host_name=host_name,
            product_base_type="render",
            product_type=product_type,
            variant=variant,
            project_settings=self.project_settings,
        )

    def create(self, product_name, instance_data, pre_create_data):
        # Only allow a single render instance to exist
        if (
                not self._get_singleton_node()
                and self.render_settings.get("apply_render_settings")
        ):
            lib_rendersettings.RenderSettings().set_default_renderer_settings()

        super().create(product_name, instance_data, pre_create_data)

    def register_callbacks(self):
        self.create_context.add_value_changed_callback(self.on_values_changed)

    def on_values_changed(self, event):
        """Update instance attribute definitions on render target changes."""
        for instance_change in event["changes"]:
            instance = instance_change["instance"]
            if instance is None:
                # Change is on context
                continue
            if instance["creator_identifier"] != self.identifier:
                continue
            changes = instance_change["changes"].get(
                "creator_attributes") or {}
            if "render_target" not in changes:
                continue
            instance.set_create_attr_defs(
                self.get_attr_defs_for_instance(instance))

    def get_attr_defs_for_instance(self, instance):
        """Return the attribute definitions for a render instance.

        The 'Local render method' attribute is only visible when the render
        target of the instance is 'Local machine rendering'.
        """
        attributes = instance["creator_attributes"]
        render_target = attributes.get("render_target", self.render_target)

        show_local_render_method = render_target == "local"

        render_target_items: dict[str, str] = {
            "local": "Local machine rendering",
            "local_no_render": "Use existing frames (local)",
            "farm": "Farm Rendering",
        }

        local_render_method_items: dict[str, str] = {
            "batch_render": "Batch Render",
            "render_sequence": "Render Sequence",
        }

        return [
            EnumDef("render_target",
                    items=render_target_items,
                    label="Render target",
                    default=self.render_target),
            EnumDef("local_render_method",
                    items=local_render_method_items,
                    label="Local render method",
                    tooltip=(
                        "Render method used when Render target is "
                        "'Local machine rendering'. Render Sequence renders "
                        "inside the current Maya session and does not "
                        "require an additional Arnold batch render license."
                    ),
                    default=self.local,
                    visible=show_local_render_method),
            BoolDef("review",
                    label="Review",
                    tooltip="Mark as reviewable",
                    default=True),
            BoolDef("extendFrames",
                    label="Extend Frames",
                    tooltip="Extends the frames on top of the previous "
                            "publish.\nIf the previous was 1001-1050 and you "
                            "would now submit 1020-1070 only the new frames "
                            "1051-1070 would be rendered and published "
                            "together with the previously rendered frames.\n"
                            "If 'overrideExistingFrame' is enabled it *will* "
                            "render any existing frames.",
                    default=False),
            BoolDef("overrideExistingFrame",
                    label="Override Existing Frame",
                    tooltip="Override existing rendered frames "
                            "(if they exist).",
                    default=True),

            # TODO: Should these move to submit_maya_deadline plugin?
            # Tile rendering
            BoolDef("tileRendering",
                    label="Render Frames In Tiles",
                    tooltip="Split each frame into Tiles X by Tiles Y "
                            "regions rendered as separate Deadline tasks "
                            "and assemble them into full frames. Not "
                            "related to tiled EXR output.",
                    default=False),
            NumberDef("tilesX",
                      label="Tiles X",
                      default=2,
                      minimum=1,
                      decimals=0),
            NumberDef("tilesY",
                      label="Tiles Y",
                      default=2,
                      minimum=1,
                      decimals=0),

            # Additional settings
            BoolDef("convertToScanline",
                    label="Convert EXR To Scanline",
                    tooltip="Convert rendered EXRs from tiled to scanline "
                            "when publishing on the farm. Compositing apps "
                            "like Nuke read scanline EXRs faster; tiled "
                            "EXRs only help to read parts of very large "
                            "images. Enable it when the renderer writes "
                            "tiled EXRs, e.g. Arnold with 'Tiled EXR' "
                            "enabled.",
                    default=False),
            BoolDef("useReferencedAovs",
                    label="Use Referenced AOVs",
                    tooltip="Consider the AOVs from referenced scenes as well",
                    default=False),

            BoolDef("renderSetupIncludeLights",
                    label="Render Setup Include Lights",
                    default=self.render_settings.get("enable_all_lights",
                                                     False))
        ]
