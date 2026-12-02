import json
from contextlib import ExitStack

import ayon_api

from ayon_core.pipeline.create.creator_plugins import (
    AutoCreator,
    ProductConvertorPlugin,
)
from ayon_maya.api import lib, plugin
from ayon_maya.api.lib import read

from maya import cmds
from maya.app.renderSetup.model import renderSetup


class MayaLegacyConvertor(ProductConvertorPlugin,
                          plugin.MayaCreatorBase):
    """Find and convert any legacy products in the scene.

    This Converter will find all legacy products in the scene and will
    transform them to the current system. Since the old products doesn't
    retain any information about their original creators, the only mapping
    we can do is based on their families.

    Its limitation is that you can have multiple creators creating product
    of the same type and there is no way to handle it. This code should
    nevertheless cover all creators that came with AYON.

    """
    identifier = "io.ayon.creators.maya.legacy"

    # Cases where the identifier or new product type doesn't correspond to the
    # original family on the legacy instances
    product_base_type_mapping = {
        "rendering": "io.ayon.creators.maya.renderlayer",
    }

    # Creator identifiers were renamed from the OpenPype namespace to the AYON
    # one (see the creators in `ayon_maya.plugins.create`). Instances stored
    # before the rename still carry the OpenPype identifier, so it has to be
    # mapped to the current one for them to be converted.
    # `MayaCreatorBase.cache_instance_data` detects those instances with
    # `LEGACY_CREATOR_IDENTIFIER_PREFIX` and caches them as legacy instances.
    creator_identifier_mapping = {
        "io.openpype.creators.maya.animation": "io.ayon.creators.maya.animation",
        "io.openpype.creators.maya.ass": "io.ayon.creators.maya.ass",
        "io.openpype.creators.maya.assproxy": "io.ayon.creators.maya.assproxy",
        "io.openpype.creators.maya.camera": "io.ayon.creators.maya.camera",
        "io.openpype.creators.maya.camerarig": "io.ayon.creators.maya.camerarig",
        "io.openpype.creators.maya.layout": "io.ayon.creators.maya.layout",
        "io.openpype.creators.maya.look": "io.ayon.creators.maya.look",
        "io.openpype.creators.maya.matchmove": "io.ayon.creators.maya.matchmove",
        "io.openpype.creators.maya.mayascene": "io.ayon.creators.maya.mayascene",
        "io.openpype.creators.maya.mayausd": "io.ayon.creators.maya.mayausd",
        "io.openpype.creators.maya.mayausdlayer": (
            "io.ayon.creators.maya.mayausdlayer"
        ),
        "io.openpype.creators.maya.model": "io.ayon.creators.maya.model",
        "io.openpype.creators.maya.multishotlayout": (
            "io.ayon.creators.maya.multishotlayout"
        ),
        "io.openpype.creators.maya.mvlook": "io.ayon.creators.maya.mvlook",
        "io.openpype.creators.maya.mvusdasset": (
            "io.ayon.creators.maya.mvusdasset"
        ),
        "io.openpype.creators.maya.mvusdcomposition": (
            "io.ayon.creators.maya.mvusdcomposition"
        ),
        "io.openpype.creators.maya.mvusdoverride": (
            "io.ayon.creators.maya.mvusdoverride"
        ),
        "io.openpype.creators.maya.oxcache": "io.ayon.creators.maya.oxcache",
        "io.openpype.creators.maya.oxrig": "io.ayon.creators.maya.oxrig",
        "io.openpype.creators.maya.pointcache": (
            "io.ayon.creators.maya.pointcache"
        ),
        "io.openpype.creators.maya.proxyabc": "io.ayon.creators.maya.proxyabc",
        "io.openpype.creators.maya.redshiftproxy": (
            "io.ayon.creators.maya.redshiftproxy"
        ),
        "io.openpype.creators.maya.renderlayer": (
            "io.ayon.creators.maya.renderlayer"
        ),
        "io.openpype.creators.maya.rendersetup": (
            "io.ayon.creators.maya.rendersetup"
        ),
        "io.openpype.creators.maya.review": "io.ayon.creators.maya.review",
        "io.openpype.creators.maya.rig": "io.ayon.creators.maya.rig",
        "io.openpype.creators.maya.setdress": "io.ayon.creators.maya.setdress",
        "io.openpype.creators.maya.unrealskeletalmesh": (
            "io.ayon.creators.maya.unrealskeletalmesh"
        ),
        "io.openpype.creators.maya.unrealstaticmesh": (
            "io.ayon.creators.maya.unrealstaticmesh"
        ),
        "io.openpype.creators.maya.unrealyeticache": (
            "io.ayon.creators.maya.unrealyeticache"
        ),
        "io.openpype.creators.maya.vrayproxy": "io.ayon.creators.maya.vrayproxy",
        "io.openpype.creators.maya.vrayscene": "io.ayon.creators.maya.vrayscene",
        "io.openpype.creators.maya.workfile": "io.ayon.creators.maya.workfile",
        "io.openpype.creators.maya.xgen": "io.ayon.creators.maya.xgen",
        "io.openpype.creators.maya.yeticache": "io.ayon.creators.maya.yeticache",
        "io.openpype.creators.maya.yetirig": "io.ayon.creators.maya.yetirig",
    }


    def find_instances(self):

        self.cache_instance_data(self.collection_shared_data)
        legacy = self.collection_shared_data.get(
            "maya_cached_legacy_instances"
        )
        if not legacy:
            return

        self.add_convertor_item("Convert legacy instances")

    def convert(self):
        self.remove_convertor_item()

        # We can't use the collected shared data cache here
        # we re-query it here directly to convert all found.
        cache = {}
        self.cache_instance_data(cache)
        legacy = cache.get("maya_cached_legacy_instances")
        if not legacy:
            return

        # From all current new style manual creators find the mapping
        # from product type to identifier
        product_base_type_to_id = {}
        for identifier, creator in self.create_context.creators.items():
            product_base_type = creator.product_base_type
            if not product_base_type:
                continue

            if product_base_type in product_base_type_to_id:
                # We have a clash of product type -> identifier. Multiple
                # new style creators use the same product type
                self.log.warning(
                    f"Clash on product type->identifier: {identifier}"
                )
            product_base_type_to_id[product_base_type] = identifier

        product_base_type_to_id.update(self.product_base_type_mapping)

        # We also embed the current 'task' into the instance since legacy
        # instances didn't store that data on the instances. The old style
        # logic was thus to be live to the current task to begin with.
        data = dict()
        data["task"] = self.create_context.get_current_task_name()
        for legacy_key, instance_nodes in legacy.items():
            creator_id = (
                self.creator_identifier_mapping.get(legacy_key)
                or product_base_type_to_id.get(legacy_key)
            )
            if creator_id is None:
                self.log.warning(
                    f"Unable to convert legacy instance with family '{legacy_key}'"
                    f" because there is no matching new creator"
                )
                continue

            creator = self.create_context.creators.get(creator_id)
            if creator is None:
                self.log.warning(
                    f"Unable to convert legacy instance with family '{legacy_key}'"
                    f" because creator '{creator_id}' is not available"
                )
                continue

            self.log.info(
                f"Converting legacy instance '{legacy_key}' to creator '{creator_id}'",
            )
            data["creator_identifier"] = creator_id
            # Legacy instance nodes can be locked (e.g. animation instances
            # created with `lock_animation_instance_on_load`). Unlock them
            # while the instance data is rewritten and restore the lock
            # afterwards.
            try:
                with ExitStack() as stack:
                    for instance_node in instance_nodes:
                        stack.enter_context(lib.unlocked(instance_node))
                    if isinstance(creator, plugin.RenderlayerCreator):
                        self._convert_per_renderlayer(
                            instance_nodes, data, creator)
                    elif isinstance(creator, AutoCreator):
                        existing_nodes = (
                            cache.setdefault("maya_cached_instance_data", {})
                            .setdefault(creator_id, [])
                        )
                        self._convert_autocreator(
                            instance_nodes, data, existing_nodes
                        )
                    else:
                        self._convert_regular(instance_nodes, data)
            except Exception as exc:  # noqa: BLE001
                # Conversion is best effort; make sure a failing family does
                # not block the conversion of the remaining legacy instances.
                self.log.warning(
                    f"Unable to convert legacy instances for family "
                    f"'{legacy_key}': {exc}",
                    exc_info=True,
                )

        # The scene changed while converting; drop the cached instance data so
        # that the creators collect the converted instances during this
        # publish instead of the legacy ones cached before the conversion.
        try:
            shared_data = self.collection_shared_data
        except Exception:  # noqa: BLE001
            # Not in a collection phase (e.g. driven by a script or a test):
            # there is no cache to clear.
            shared_data = None
        if shared_data is not None:
            shared_data.pop("maya_cached_instance_data", None)
            shared_data.pop("maya_cached_legacy_instances", None)

    def _convert_autocreator(self, instance_nodes, data, existing_nodes):
        # AutoCreator instances (e.g. workfileMain) must be singletons in the
        # scene. Reuse/convert at most one legacy node when no AYON node exists
        # yet, and remove any redundant legacy duplicates.
        nodes_to_remove = list(instance_nodes)
        if not existing_nodes and nodes_to_remove:
            primary_node = nodes_to_remove.pop(0)
            self._convert_regular([primary_node], data)
            existing_nodes.append(primary_node)

        for duplicate_node in nodes_to_remove:
            if not cmds.objExists(duplicate_node):
                continue
            if cmds.referenceQuery(duplicate_node, isNodeReferenced=True):
                self.log.warning(
                    "Skipping removal of referenced duplicate legacy instance "
                    f"'{duplicate_node}'"
                )
                continue
            self.log.info(
                f"Removing duplicate legacy instance '{duplicate_node}' "
                f"because '{existing_nodes[0]}' already exists."
            )
            cmds.delete(duplicate_node)

    def _convert_regular(self, instance_nodes, data):
        # We only imprint the creator identifier for it to identify
        # as the new style creator
        for instance_node in instance_nodes:
            try:
                with lib.unlocked(instance_node):
                    self.imprint_instance_node(instance_node,
                                               data=data.copy())
            except RuntimeError as exc:
                self.log.warning(
                    "Unable to convert legacy instance '%s': %s",
                    instance_node, exc
                )

    def _convert_per_renderlayer(self, instance_nodes, data, creator):
        # Split the instance into an instance per layer
        rs = renderSetup.instance()
        layers = rs.getRenderLayers()
        if not layers:
            self.log.error(
                "Can't convert legacy renderlayer instance because no existing"
                " renderSetup layers exist in the scene."
            )
            return

        creator_attribute_names = {
            attr_def.key for attr_def in creator.get_instance_attr_defs()
        }
        project_name = self.create_context.get_current_project_name()

        for instance_node in instance_nodes:
            self._convert_renderlayer_instance(
                instance_node,
                data,
                creator,
                layers,
                creator_attribute_names,
                project_name,
            )

    def _convert_renderlayer_instance(
        self,
        instance_node,
        data,
        creator,
        layers,
        creator_attribute_names,
        project_name,
    ):
        # Read the instance data before changing the scene so that an
        # instance which can't be converted does not leave a half converted
        # render setup behind.
        original_data = read(instance_node)

        # Attributes that must not be copied to the new instance nodes:
        # - `renderlayer` is the message attribute linking an instance node
        #   to its render layer and is created for the new node itself.
        # - `cbId` is a Maya artifact for nodes inside a reference.
        original_data.pop("renderlayer", None)
        original_data.pop("cbId", None)

        # `read` returns the JSON encoded attributes as strings; decode them
        # so `imprint_instance_node` can store them on the new nodes.
        for key in ("creator_attributes", "publish_attributes"):
            value = original_data.get(key)
            if isinstance(value, str):
                try:
                    value = json.loads(value) if value else {}
                except ValueError:
                    self.log.warning(
                        "Ignoring invalid JSON stored on "
                        f"'{instance_node}.{key}'"
                    )
                    value = {}
            if not isinstance(value, dict):
                value = {}
            original_data[key] = value

        # OpenPype stored the folder path as `asset`, AYON as `folderPath`.
        # Instances saved by recent OpenPype versions only store
        # `folderPath`, so both keys need to be supported. Values stored as
        # `asset` (and legacy `folderPath` values copied from it) are folder
        # names, while AYON folder paths always start with a slash.
        folder_path = original_data.get("folderPath")
        asset_name = original_data.get("asset")
        if not folder_path and not asset_name:
            self.log.warning(
                f"Skipping legacy renderlayer instance '{instance_node}' "
                f"because it does not store a folder path ('asset' or "
                f"'folderPath')"
            )
            return

        folder_entity = None
        if folder_path and folder_path.startswith("/"):
            folder_entity = ayon_api.get_folder_by_path(
                project_name, folder_path
            )
            if folder_entity is None:
                folder_name = asset_name or folder_path
                if not folder_name:
                    self.log.warning(
                        f"Skipping legacy renderlayer instance '{instance_node}' "
                        f"because folder '{folder_path or asset_name}' was not found "
                        f"in project '{project_name}'"
                    )
                    return
                folder_entity = ayon_api.get_folder_by_name(
                    project_name, folder_name
                )
        # Legacy instances that store their task should keep it; Avalon era
        # instances did not store one and lived on the current task instead.
        task_name = original_data.get("task") or data["task"]
        task_entity = ayon_api.get_task_by_name(
            project_name, folder_entity["id"], task_name
        )

        # An OpenPype era instance node is linked to its own render layer
        # through the `renderlayer` message attribute, while an Avalon era
        # instance represented all render layers at once.
        if cmds.attributeQuery(
                "renderlayer", node=instance_node, exists=True):
            layer = self._get_instance_node_layer(instance_node, layers)
            if layer is None:
                self.log.warning(
                    f"Skipping legacy renderlayer instance '{instance_node}' "
                    f"because its render layer no longer exists in the scene"
                )
                return
            # Keep the variant stored on the instance node; it is what the
            # legacy product name was created from.
            layer_variants = {
                layer.name(): original_data.get("variant") or layer.name()
            }
            target_layers = [layer]
        else:
            # A single instance represented every render layer, so let each
            # layer use its own name as variant again.
            layer_variants = {
                layer.name(): layer.name() for layer in layers
            }
            target_layers = layers

        # Ensure the new style singleton node exists (or is migrated from the
        # legacy creator identifier) before creating layer instance nodes.
        self._ensure_renderlayer_singleton(creator)

        # The product type gets converted to the new product type (this
        # is due to "rendering" being converted to "renderlayer")
        original_data["productBaseType"] = creator.product_base_type

        # Some creators (e.g. the render creator) define their attribute
        # defs per instance, so the keys stored on the legacy instance node
        # have to be used in addition to the creator attribute defs.
        creator_attribute_keys = set(creator_attribute_names)
        stored_keys = original_data.get("__creator_attributes_keys")
        if isinstance(stored_keys, str):
            creator_attribute_keys.update(
                key for key in stored_keys.split(",") if key
            )

        # Convert to creator attributes when relevant
        creator_attributes = original_data["creator_attributes"]
        for key in list(original_data.keys()):
            # Iterate in order of the original attributes to preserve order
            # in the output creator attributes
            if key in creator_attribute_keys:
                creator_attributes[key] = original_data.pop(key)

        # For layer in maya layers
        for layer in target_layers:
            layer_variant = layer_variants[layer.name()]
            layer_instance_node = creator.find_layer_instance_node(layer)
            if not layer_instance_node:
                # TODO: Make function public
                layer_instance_node = creator._create_layer_instance_node(
                    layer
                )

            # Transfer the main attributes of the original instance
            layer_data = original_data.copy()
            # Copy the creator attributes too so imprinting one layer
            # instance can't change them for the next layer.
            layer_data["creator_attributes"] = dict(
                original_data["creator_attributes"]
            )
            layer_data.update(data)
            layer_data["task"] = task_name
            layer_data["variant"] = layer_variant
            # recreate product name as without it would be
            # `renderingMain` vs correct `renderMain`
            layer_data["productName"] = creator.get_product_name(
                project_name,
                folder_entity,
                task_entity,
                layer_variant,
            )

            self.imprint_instance_node(layer_instance_node,
                                       data=layer_data)

        # Delete the legacy instance node
        cmds.delete(instance_node)

    def _ensure_renderlayer_singleton(self, creator):
        """Return the singleton node of the renderlayer creator.

        The singleton node tells the creator that the render setup render
        layers should be collected as instances. A singleton node stored with
        a legacy creator identifier is migrated so that the creator finds it
        again instead of a duplicate being created next to it.
        """
        # TODO: Make function public
        singleton_node = creator._get_singleton_node()
        if singleton_node:
            return singleton_node

        singleton_node = self._adopt_legacy_singleton_node(creator)
        if singleton_node:
            return singleton_node

        return creator.create_singleton_node()

    def _adopt_legacy_singleton_node(self, creator):
        """Adopt the singleton node created by a legacy creator identifier."""
        for legacy_identifier, identifier in (
                self.creator_identifier_mapping.items()):
            if identifier != creator.identifier:
                continue
            for node in lib.lsattr(
                    "pre_creator_identifier", legacy_identifier):
                self.log.info(
                    f"Migrating legacy renderlayer singleton node '{node}' "
                    f"from identifier '{legacy_identifier}' to "
                    f"'{creator.identifier}'"
                )
                with lib.unlocked(node):
                    lib.set_attribute(
                        "pre_creator_identifier", creator.identifier, node
                    )
                return node
        return None

    @staticmethod
    def _get_instance_node_layer(instance_node, layers):
        """Return the render layer a legacy instance node is linked to."""
        sources = cmds.listConnections(
            f"{instance_node}.renderlayer",
            source=True,
            destination=False,
        ) or []
        source_names = {lib.get_node_name(source) for source in sources}
        for layer in layers:
            if lib.get_node_name(layer.name()) in source_names:
                return layer
        return None
