"""Plugin for Ayon Maya API."""
from __future__ import annotations
import collections
import contextlib
import json
import logging
import os
from typing import Any
from urllib.parse import urlparse

import ayon_api

from ayon_core.lib import BoolDef, Logger, NumberDef
from ayon_core.pipeline import (
    AVALON_INSTANCE_ID,
    AYON_INSTANCE_ID,
    Anatomy,
    AutoCreator,
    CreatedInstance,
    Creator,
    CreatorError,
    HiddenCreator,
    LoaderPlugin,
    get_current_project_name,
    publish,
)
from ayon_core.pipeline.create import (
    CreateContext,
    TaskNotSetError,
    TemplateFillError,
)
from ayon_core.pipeline.entity_uri import parse_ayon_entity_uri
from ayon_core.pipeline.load import (
    ContainerItem,
    LoadError,
    LoadItem,
    LoadPlugin,
    RepresentationContext,
)
from ayon_core.settings import get_project_settings

from maya import cmds
from maya.app.renderSetup.model import renderSetup, renderLayer
from pyblish.api import ContextPlugin, InstancePlugin

from . import lib
from .lib import imprint, read, unlocked
from .pipeline import containerise, ls, parse_container

log = Logger.get_logger()
SETTINGS_CATEGORY = "maya"


def _get_attr(node, attr, default=None):
    """Helper to get attribute which allows attribute to not exist."""
    if not cmds.attributeQuery(attr, node=node, exists=True):
        return default
    return cmds.getAttr("{}.{}".format(node, attr))


# Backwards compatibility: these functions has been moved to lib.
def get_reference_node(*args, **kwargs):
    """Get the reference node from the container members

    Deprecated:
        This function was moved and will be removed in 3.16.x.
    """
    msg = "Function 'get_reference_node' has been moved."
    log.warning(msg)
    cmds.warning(msg)
    return lib.get_reference_node(*args, **kwargs)


def get_reference_node_parents(*args, **kwargs):
    """
    Deprecated:
        This function was moved and will be removed in 3.16.x.
    """
    msg = "Function 'get_reference_node_parents' has been moved."
    log.warning(msg)
    cmds.warning(msg)
    return lib.get_reference_node_parents(*args, **kwargs)


def get_ayon_entity_uri_from_representation_context(context: dict) -> str:
    """Resolve AYON Entity URI from representation context.

    Note:
        The representation context is the `get_representation_context` dict
        containing the `project`, `folder, `representation` and so forth.
        It is not the representation entity `context` key.

    Arguments:
        context (dict): The representation context.

    Raises:
        RuntimeError: Unable to resolve to a single valid URI.

    Returns:
        str: The AYON entity URI.

    """
    # TODO: This is a 1:1 copy from ayon-houdini and may be good to refactor
    #    and de-duplicate across the codebase, e.g. to core functionality
    project_name = context["project"]["name"]
    representation_id = context["representation"]["id"]
    response = ayon_api.post(
        f"projects/{project_name}/uris",
        entityType="representation",
        ids=[representation_id])
    if response.status_code != 200:
        raise RuntimeError(
            f"Unable to resolve AYON entity URI for '{project_name}' "
            f"representation id '{representation_id}': {response.text}"
        )
    uris = response.data["uris"]
    if len(uris) != 1:
        raise RuntimeError(
            f"Unable to resolve AYON entity URI for '{project_name}' "
            f"representation id '{representation_id}' to single URI. "
            f"Received data: {response.data}"
        )
    return _convert_uri(uris[0]["uri"])


def _convert_uri(uri: str) -> str:
    """Convert an AYON entity URI to its hero version.

    Args:
        uri (str): The AYON entity URI to convert.

    Returns:
        str: The converted hero AYON entity URI.

    """
    results = parse_ayon_entity_uri(uri)
    version = results["version"]
    # strip the "v" from version and convert to int
    version_number = int(version[1:])
    if version_number > 0:
        return uri

    scheme = urlparse(uri).scheme
    return (
        "{scheme}://{project}{folder_path}?product={product}&version=hero"
        "&representation={representation}".format(
            scheme=scheme,
            project=results["project"],
            folder_path=results["folderPath"],
            product=results["product"],
            representation=results["representation"]
        )
    )


class MayaCreatorBase:
    @staticmethod
    def cache_instance_data(shared_data):
        """Cache instances for Creators to shared data.

        Create `maya_cached_instance_data` key when needed in shared data and
        fill it with all collected instances from the scene under its
        respective creator identifiers.

        If legacy instances are detected in the scene, create
        `maya_cached_legacy_instances` there and fill it with
        all legacy products under product type as a key.

        Args:
            Dict[str, Any]: Shared data.

        """
        if shared_data.get("maya_cached_instance_data") is None:
            cache = dict()
            cache_legacy = dict()

            for node in cmds.ls(type="objectSet"):

                if _get_attr(node, attr="id") not in {
                    AYON_INSTANCE_ID, AVALON_INSTANCE_ID
                }:
                    continue

                creator_id = _get_attr(node, attr="creator_identifier")
                if creator_id is not None:
                    # creator instance
                    cache.setdefault(creator_id, []).append(node)
                else:
                    # legacy instance
                    family = _get_attr(node, attr="family")
                    if family is None:
                        # must be a broken instance
                        continue

                    cache_legacy.setdefault(family, []).append(node)

            shared_data["maya_cached_instance_data"] = cache
            shared_data["maya_cached_legacy_instances"] = cache_legacy
        return shared_data

    def get_publish_families(self):
        """Return families for the instances of this creator.

        Allow a Creator to define multiple families so that a creator can
        e.g. specify `usd` and `usdMaya` and another USD creator can also
        specify `usd` but apply different extractors like `usdMultiverse`.

        There is no need to override this method if you only have the
        'product_base_type' required for publish filtering.

        Returns:
            list: families for instances of this creator

        """
        return []

    def imprint_instance_node(self, node, data):

        # We never store the instance_node as value on the node since
        # it's the node name itself
        data.pop("instance_node", None)
        data.pop("instance_id", None)

        # Don't store `families` since it's up to the creator itself
        # to define the initial publish families - not a stored attribute of
        # `families`
        data.pop("families", None)

        # We store creator attributes at the root level and assume they
        # will not clash in names with `product`, `task`, etc. and other
        # default names. This is just so these attributes in many cases
        # are still editable in the maya UI by artists.
        # note: pop to move to end of dict to sort attributes last on the node
        creator_attributes = data.pop("creator_attributes", {})

        # We only flatten value types which `imprint` function supports
        json_creator_attributes = {}
        for key, value in dict(creator_attributes).items():
            if isinstance(value, (list, tuple, dict)):
                creator_attributes.pop(key)
                json_creator_attributes[key] = value

        # Flatten remaining creator attributes to the node itself
        data.update(creator_attributes)

        # We know the "publish_attributes" will be complex data of
        # settings per plugins, we'll store this as a flattened json structure
        # pop to move to end of dict to sort attributes last on the node
        data["publish_attributes"] = json.dumps(
            data.pop("publish_attributes", {})
        )

        # Persist the non-flattened creator attributes (special value types,
        # like multiselection EnumDef)
        data["creator_attributes"] = json.dumps(json_creator_attributes)

        # Since we flattened the data structure for creator attributes we want
        # to correctly detect which flattened attributes should end back in the
        # creator attributes when reading the data from the node, so we store
        # the relevant keys as a string
        data["__creator_attributes_keys"] = ",".join(creator_attributes.keys())

        # Kill any existing attributes just so we can imprint cleanly again
        with lib.undo_chunk():
            for attr in data.keys():
                if cmds.attributeQuery(attr, node=node, exists=True):
                    cmds.deleteAttr("{}.{}".format(node, attr))

            for key, value in data.copy().items():
                if value is None:
                    self.log.debug(
                        f"Skipping attribute '{node}.{key}' due to None value"
                    )
                    data.pop(key)

            return imprint(node, data)

    def read_instance_node(self, node):
        node_data = read(node)

        # Never care about a cbId attribute on the object set
        # being read as 'data'
        node_data.pop("cbId", None)

        # Make sure we convert any creator attributes from the json string
        creator_attributes = node_data.get("creator_attributes")
        if creator_attributes:
            node_data["creator_attributes"] = json.loads(creator_attributes)
        else:
            node_data["creator_attributes"] = {}

        # Move the relevant attributes into "creator_attributes" that
        # we flattened originally
        creator_attribute_keys = node_data.pop("__creator_attributes_keys",
                                               "").split(",")
        for key in creator_attribute_keys:
            if key in node_data:
                node_data["creator_attributes"][key] = node_data.pop(key)

        # Make sure we convert any publish attributes from the json string
        publish_attributes = node_data.get("publish_attributes")
        if publish_attributes:
            node_data["publish_attributes"] = json.loads(publish_attributes)

        # Explicitly re-parse the node name
        node_data["instance_node"] = node
        node_data["instance_id"] = node

        # If the creator plug-in specifies
        families = self.get_publish_families()
        if families:
            node_data["families"] = families

        return node_data

    def _default_collect_instances(self):
        self.cache_instance_data(self.collection_shared_data)
        cached_instances = (
            self.collection_shared_data["maya_cached_instance_data"]
        )
        for node in cached_instances.get(self.identifier, []):
            node_data = self.read_instance_node(node)

            created_instance = CreatedInstance.from_existing(node_data, self)
            self._add_instance_to_context(created_instance)

    @lib.undo_chunk()
    def _default_update_instances(self, update_list):

        for created_inst, _changes in update_list:
            data = created_inst.data_to_store()
            node = data.get("instance_node")
            if not node or not cmds.objExists(node):
                self.log.warning(
                    f"Skipping update for missing instance node: '{node}'"
                )
                continue
            with unlocked(node):
                self.imprint_instance_node(node, data)

    @lib.undo_chunk()
    def _default_remove_instances(self, instances):
        """Remove specified instance from the scene.

        This is only removing `id` parameter so instance is no longer
        instance, because it might contain valuable data for artist.

        """
        for instance in instances:
            node = instance.data.get("instance_node")
            if node:
                cmds.lockNode(node, lock=False)
                cmds.delete(node)

            self._remove_instance_from_context(instance)


class MayaCreator(Creator, MayaCreatorBase):

    settings_category = "maya"

    def create(self, product_name, instance_data, pre_create_data):

        members = list()
        if pre_create_data.get("use_selection"):
            members = cmds.ls(selection=True)

        # Allow a Creator to define multiple families
        publish_families = self.get_publish_families()
        if publish_families:
            families = instance_data.setdefault("families", [])
            for family in self.get_publish_families():
                if family not in families:
                    families.append(family)

        with lib.undo_chunk():
            instance_node = cmds.sets(members, name=product_name)
            instance_data["instance_node"] = instance_node

            product_type = instance_data.get("productType")
            if not product_type:
                product_type = self.product_base_type

            instance = CreatedInstance(
                product_base_type=self.product_base_type,
                product_type=product_type,
                product_name=product_name,
                data=instance_data,
                creator=self,
            )
            self._add_instance_to_context(instance)

            self.imprint_instance_node(instance_node,
                                       data=instance.data_to_store())

            if pre_create_data.get("lock_instance", False):
                cmds.lockNode(instance_node, lock=True)

            return instance

    def collect_instances(self):
        return self._default_collect_instances()

    def update_instances(self, update_list):
        return self._default_update_instances(update_list)

    def remove_instances(self, instances):
        return self._default_remove_instances(instances)

    def get_pre_create_attr_defs(self):
        return [
            BoolDef("use_selection",
                    label="Use selection",
                    default=True)
        ]


class MayaAutoCreator(AutoCreator, MayaCreatorBase):
    """Automatically triggered creator for Maya.

    The plugin is not visible in UI, and 'create' method does not expect
        any arguments.
    """

    settings_category = "maya"

    def collect_instances(self):
        return self._default_collect_instances()

    def update_instances(self, update_list):
        return self._default_update_instances(update_list)

    def remove_instances(self, instances):
        return self._default_remove_instances(instances)


class MayaHiddenCreator(HiddenCreator, MayaCreatorBase):
    """Hidden creator for Maya.

    The plugin is not visible in UI, and it does not have strictly defined
        arguments for 'create' method.
    """

    settings_category = "maya"

    def create(self, *args, **kwargs):
        return MayaCreator.create(self, *args, **kwargs)

    def collect_instances(self):
        return self._default_collect_instances()

    def update_instances(self, update_list):
        return self._default_update_instances(update_list)

    def remove_instances(self, instances):
        return self._default_remove_instances(instances)


def ensure_namespace(namespace):
    """Make sure the namespace exists.

    Args:
        namespace (str): The preferred namespace name.

    Returns:
        str: The generated or existing namespace

    """
    exists = cmds.namespace(exists=namespace)
    if exists:
        return namespace
    else:
        return cmds.namespace(add=namespace)


class RenderlayerCreator(Creator, MayaCreatorBase):
    """Creator which creates an instance per renderlayer in the workfile.

    Create and manages renderlayer product per renderLayer in workfile.
    This generates a singleton node in the scene which, if it exists, tells the
    Creator to collect Maya rendersetup renderlayers as individual instances.
    As such, triggering create doesn't actually create the instance node per
    layer but only the node which tells the Creator it may now collect
    an instance per renderlayer.

    """
    settings_category = "maya"
    # These are required to be overridden in subclass
    singleton_node_name = ""

    def _get_singleton_node(self, return_all=False):
        nodes = lib.lsattr("pre_creator_identifier", self.identifier)
        if nodes:
            return nodes if return_all else nodes[0]

    def create(self, product_name, instance_data, pre_create_data):
        if not self._get_singleton_node():
            self.create_singleton_node()

        variant_name: str = instance_data.get("variant", "Main")

        # Create a new renderlayer to represent the new instance
        rs = renderSetup.instance()
        render_layer = rs.createRenderLayer(variant_name)
        collection = render_layer.createCollection("defaultCollection")
        collection.getSelector().setPattern('*')

        # Ensure a node exists to persist the data to
        instance_node = self._create_layer_instance_node(render_layer)
        instance_data["instance_node"] = instance_node
        instance_data["creator_identifier"] = self.identifier
        instance_data["productName"] = product_name
        self.imprint_instance_node(instance_node,
                                   data=instance_data)

        # By RenderLayerCreator.create we make it so that the renderlayer
        # instances directly appear even though it just collects scene
        # renderlayers. This doesn't actually 'create' any scene contents.
        self.collect_instances()

    def create_singleton_node(self):
        if self._get_singleton_node():
            raise CreatorError("A Render instance already exists - only "
                               "one can be configured.")

        with lib.undo_chunk():
            node = cmds.sets(empty=True, name=self.singleton_node_name)
            lib.imprint(node, data={
                "pre_creator_identifier": self.identifier
            })

        return node

    def collect_instances(self):
        # We only collect if the global render instance exists
        if not self._get_singleton_node():
            return

        host_name = self.create_context.host_name
        project_name = self.create_context.get_current_project_name()
        rs = renderSetup.instance()
        layers = rs.getRenderLayers()
        fallback_product_type = None
        product_type_items = self.get_product_type_items()
        if product_type_items:
            fallback_product_type = product_type_items[0].product_type

        for layer in layers:
            layer_instance_node = self.find_layer_instance_node(layer)
            if layer_instance_node:
                data = self.read_instance_node(layer_instance_node)
                if data.get("variant") != layer.name():
                    folder_path = data.get("folderPath")
                    try:
                        data["productName"] = self.get_product_name(
                            project_name,
                            self.create_context.get_folder_entity(folder_path),
                            self.create_context.get_task_entity(
                                folder_path, data.get("task")
                            ),
                            layer.name(),
                            host_name,
                            product_type=data.get("productType"),
                        )
                        data["variant"] = layer.name()
                    except (TaskNotSetError, TemplateFillError):
                        self.log.warning(
                            "Unable to rename product '%s' to renderlayer "
                            "name '%s' because its folder or task is invalid.",
                            data.get("productName"), layer.name()
                        )
                instance = CreatedInstance.from_existing(data, creator=self)
            else:
                # No existing scene instance node for this layer. Note that
                # this instance will not have the `instance_node` data yet
                # until it's been saved/persisted at least once.
                folder_entity = self.create_context.get_current_folder_entity()
                folder_path: str = folder_entity["path"]
                task_entity = self.create_context.get_current_task_entity()
                task_name: str = task_entity["name"]
                instance_data = {
                    "folderPath": folder_path,
                    "task": task_name,
                    "variant": layer.name(),
                }
                product_name = self.get_product_name(
                    project_name,
                    folder_entity,
                    task_entity,
                    layer.name(),
                    host_name,
                    product_type=fallback_product_type,
                )
                instance = CreatedInstance(
                    product_base_type=self.product_base_type,
                    product_type=fallback_product_type,
                    product_name=product_name,
                    data=instance_data,
                    creator=self
                )

            instance.transient_data["layer"] = layer
            self._add_instance_to_context(instance)

    def find_layer_instance_node(self, layer):
        connected_sets = cmds.listConnections(
            "{}.message".format(layer.name()),
            source=False,
            destination=True,
            type="objectSet"
        ) or []

        for node in connected_sets:
            if not cmds.attributeQuery("creator_identifier",
                                       node=node,
                                       exists=True):
                continue

            creator_identifier = cmds.getAttr(node + ".creator_identifier")
            if creator_identifier == self.identifier:
                self.log.info("Found node: {}".format(node))
                return node

    def _create_layer_instance_node(self, layer):

        # We only collect if a CreateRender instance exists
        create_render_set = self._get_singleton_node()
        if not create_render_set:
            raise CreatorError("Creating a renderlayer instance node is not "
                               "allowed if no 'CreateRender' instance exists")

        namespace = "_{}".format(self.singleton_node_name)
        namespace = ensure_namespace(namespace)

        name = "{}:{}".format(namespace, layer.name())
        render_set = cmds.sets(name=name, empty=True)

        # Keep an active link with the renderlayer so we can retrieve it
        # later by a physical maya connection instead of relying on the layer
        # name
        cmds.addAttr(render_set, longName="renderlayer", at="message")
        cmds.connectAttr("{}.message".format(layer.name()),
                         "{}.renderlayer".format(render_set), force=True)

        # Add the set to the 'CreateRender' set.
        cmds.sets(render_set, forceElement=create_render_set)

        return render_set

    def update_instances(self, update_list):
        # We only generate the persisting layer data into the scene once
        # we save with the UI on e.g. validate or publish
        for instance, _changes in update_list:
            instance_node = instance.data.get("instance_node")

            # Ensure a node exists to persist the data to
            if not instance_node:
                layer = instance.transient_data["layer"]
                instance_node = self._create_layer_instance_node(layer)
                instance.data["instance_node"] = instance_node

            self.imprint_instance_node(instance_node,
                                       data=instance.data_to_store())

    def imprint_instance_node(self, node, data):
        # Do not ever try to update the `renderlayer` since it'll try
        # to remove the attribute and recreate it but fail to keep it a
        # message attribute link. We only ever imprint that on the initial
        # node creation.
        # TODO: Improve how this is handled
        data.pop("renderlayer", None)
        data.get("creator_attributes", {}).pop("renderlayer", None)

        return super().imprint_instance_node(node, data=data)

    def remove_instances(self, instances):
        """Remove specified instances from the scene.

        This is only removing `id` parameter so instance is no longer
        instance, because it might contain valuable data for artist.

        """
        for instance in instances:
            self._remove_instance_from_context(instance)

            # Remove the stored settings per renderlayer too
            node = instance.data.get("instance_node")
            if node and cmds.objExists(node):
                cmds.delete(node)

            # Also delete the renderlayer, because with the singleton still
            # existing it'll just mean it'll get recreated on collect
            layer = instance.transient_data.get("layer")
            if layer:
                renderLayer.delete(layer)

        # If no render instances are remaining, then remove the singleton node
        # as well.
        has_render_instances = any(
            instance.get("creator_identifier") == self.identifier
            for instance in self.create_context.instances
        )
        if not has_render_instances:
            nodes = self._get_singleton_node(return_all=True)
            if nodes:
                cmds.delete(nodes)


def get_load_color_for_product_base_type(product_base_type, settings=None):
    """Get color for product type from settings.

    Args:
        product_base_type (str): Product base type.
        settings (Optional[dict]): Settings dictionary.

    Returns:
        Union[tuple[float, float, float], None]: RGB color.

    """
    if settings is None:
        settings = get_project_settings(get_current_project_name())

    colors = settings["maya"]["load"]["colors"]
    color = colors.get(product_base_type)
    if not color:
        return None

    if len(color) == 3:
        red, green, blue = color
    elif len(color) == 4:
        red, green, blue, _ = color
    else:
        raise ValueError("Invalid color definition {}".format(str(color)))

    if isinstance(red, int):
        red = red / 255.0
        green = green / 255.0
        blue = blue / 255.0
    return red, green, blue


class Loader(LoaderPlugin):
    hosts = ["maya"]
    settings_category = SETTINGS_CATEGORY
    load_settings = {}  # defined in settings

    use_ayon_entity_uri = False

    @classmethod
    def filepath_from_context(cls, context):
        # TODO: This is a 1:1 copy from ayon-houdini and may be good to
        #  refactor and de-duplicate across the codebase, e.g. to core
        if cls.use_ayon_entity_uri:
            return get_ayon_entity_uri_from_representation_context(context)

        return super().filepath_from_context(context)

    @classmethod
    def apply_settings(cls, project_settings):
        super().apply_settings(project_settings)
        cls.load_settings = project_settings['maya']['load']

    def get_custom_namespace_and_group(self, context, options, loader_key):
        """Queries Settings to get custom template for namespace and group.

        Group template might be empty >> this forces to not wrap imported items
        into separate group.

        Args:
            context (dict)
            options (dict): artist modifiable options from dialog
            loader_key (str): key to get separate configuration from Settings
                ('reference_loader'|'import_loader')
        """
        return get_custom_namespace_and_group(
            self.load_settings[loader_key],
            self.get_namespace_template_data(context),
            options,
            loader_key,
        )

    def get_namespace_template_data(self, context: dict) -> dict:
        """Get namespace template data

        Args:
            context (dict): Context data

        Returns:
            dict: template data for getting namespace
        """
        return get_namespace_template_data(
            context["folder"], context["product"]
        )


def get_namespace_template_data(
    folder_entity: dict[str, Any], product_entity: dict[str, Any]
) -> dict[str, Any]:
    """Template data to fill namespace and group name templates with.

    Args:
        folder_entity (dict[str, Any]): Folder of the loaded product.
        product_entity (dict[str, Any]): Loaded product.

    Returns:
        dict[str, Any]: Template data.

    """
    product_type = product_entity["productType"]
    product_base_type = (
        product_entity.get("productBaseType") or product_type
    )

    return {
        "folder": {
            "name": folder_entity["name"],
        },
        "product": {
            "name": product_entity["name"],
            "type": product_type,
            "basetype": product_base_type,
            # Backwards compatibility
            "baseType": product_base_type,
        },
    }


def get_custom_namespace_and_group(
    custom_naming: dict[str, Any],
    template_data: dict[str, Any],
    options: dict[str, Any],
    loader_key: str,
) -> tuple[str, str, dict[str, Any]]:
    """Namespace and group name from the templates in settings.

    Group template might be empty >> this forces to not wrap imported items
    into separate group.

    Args:
        custom_naming (dict[str, Any]): Settings with 'namespace' and
            'group_name' templates.
        template_data (dict[str, Any]): Data to fill the templates with.
        options (dict[str, Any]): Load options, 'attach_to_root' is set.
        loader_key (str): Settings key of the templates, used in log
            messages.

    Returns:
        tuple[str, str, dict[str, Any]]: Group name template, namespace and
            options.

    """
    attach_to_root = options.get("attach_to_root", True)

    if not custom_naming["namespace"]:
        raise LoadError("No namespace specified in "
                        "Maya ReferenceLoader settings")
    elif not custom_naming["group_name"]:
        log.debug("No custom group_name, no group will be created.")
        attach_to_root = False

    options["attach_to_root"] = attach_to_root
    formatting_data = dict(template_data)
    namespace_template = custom_naming["namespace"]
    group_name_template = custom_naming["group_name"]

    # Backwards compatibilty: log out old formatting options
    for old_key, new_key in (
        ("{family}", "{product[basetype]}"),
        ("{asset_name}", "{folder[name]}"),
        ("{asset_type}", "asset"),
        ("{subset}", "asset"),
    ):
        if old_key in namespace_template:
            log.warning(
                f"Using deprecated template key '{old_key}'"
                f" in ayon+settings://maya/load/{loader_key}/namespace"
            )
            namespace_template = namespace_template.replace(
                old_key, new_key
            )

        if old_key in group_name_template:
            log.warning(
                f"Using deprecated template key '{old_key}'"
                f" in ayon+settings://maya/load/{loader_key}/group_name"
            )
            group_name_template = group_name_template.replace(
                old_key, new_key
            )

    custom_namespace = namespace_template.format(**formatting_data)

    # Keep namespace dynamic, because we want to use the actual resolved
    # unique namespace to format with instead
    formatting_data["namespace"] = "{namespace}"
    custom_group_name = group_name_template.format(**formatting_data)

    return custom_group_name, custom_namespace, options


def update_reference_container(
    node: str,
    path: str,
    file_url: str,
    representation_entity: dict[str, Any],
    project_name: str,
    log: logging.Logger,
) -> None:
    """Update the reference of a container to another file.

    Args:
        node (str): Container objectSet.
        path (str): Path of the file to reference.
        file_url (str): Path to set on the reference, e.g. with the root
            replaced by an environment variable.
        representation_entity (dict[str, Any]): Representation to update
            to.
        project_name (str): Project of the representation.
        log (logging.Logger): Logger.

    """
    # Get reference node from container members
    members = lib.get_container_members(node)
    reference_node = lib.get_reference_node(members, log)
    if reference_node is None:
        raise LoadError("No reference node found in container")
    namespace = cmds.referenceQuery(reference_node, namespace=True)

    repre_name = representation_entity["name"]
    file_type = {
        "ma": "mayaAscii",
        "mb": "mayaBinary",
        "abc": "Alembic",
        "fbx": "FBX",
        "usd": "USD Import"
    }.get(repre_name)

    if file_type is None:
        raise LoadError(f"Unsupported representation: {representation_entity}")

    assert os.path.exists(path), "%s does not exist." % path

    # Need to save alembic settings and reapply, cause referencing resets
    # them to incoming data.
    alembic_attrs = ["speed", "offset", "cycleType", "time"]
    alembic_data = {}
    if repre_name == "abc":
        alembic_nodes = cmds.ls(
            "{}:*".format(namespace), type="AlembicNode"
        )
        if alembic_nodes:
            for attr in alembic_attrs:
                node_attr = "{}.{}".format(alembic_nodes[0], attr)
                data = {
                    "input": lib.get_attribute_input(node_attr),
                    "value": cmds.getAttr(node_attr)
                }

                alembic_data[attr] = data
        else:
            log.debug("No alembic nodes found in {}".format(members))

    try:
        cmds.file(file_url,
                  loadReference=reference_node,
                  type=file_type,
                  returnNewNodes=True)
    except RuntimeError as exc:
        # When changing a reference to a file that has load errors the
        # command will raise an error even if the file is still loaded
        # correctly (e.g. when raising errors on Arnold attributes)
        # When the file is loaded and has content, we consider it's fine.
        if not cmds.referenceQuery(reference_node, isLoaded=True):
            raise

        content = cmds.referenceQuery(reference_node,
                                      nodes=True,
                                      dagPath=True)
        if not content:
            raise

        log.warning("Ignoring file read error:\n%s", exc)

    # Reapply alembic settings.
    if repre_name == "abc" and alembic_data:
        alembic_nodes = cmds.ls(
            "{}:*".format(namespace), type="AlembicNode"
        )
        if alembic_nodes:
            alembic_node = alembic_nodes[0]  # assume single AlembicNode
            for attr, data in alembic_data.items():
                node_attr = "{}.{}".format(alembic_node, attr)
                input = lib.get_attribute_input(node_attr)
                if data["input"]:
                    if data["input"] != input:
                        cmds.connectAttr(
                            data["input"], node_attr, force=True
                        )
                else:
                    if input:
                        cmds.disconnectAttr(input, node_attr)
                    cmds.setAttr(node_attr, data["value"])

    # Fix PLN-40 for older containers created with AYON that had the
    # `.verticesOnlySet` set to True.
    if cmds.getAttr("{}.verticesOnlySet".format(node)):
        log.info("Setting %s.verticesOnlySet to False", node)
        cmds.setAttr("{}.verticesOnlySet".format(node), False)

    # Remove any placeHolderList attribute entries from the set that
    # are remaining from nodes being removed from the referenced file.
    members = cmds.sets(node, query=True)
    invalid = [x for x in members if ".placeHolderList" in x]
    if invalid:
        cmds.sets(invalid, remove=node)

    # Update metadata
    for attr_name, value in [
        ("representation", representation_entity["id"]),
        ("project_name", project_name),
    ]:
        lib.set_attribute(node=node, attribute=attr_name, value=value)
    # When an animation or pointcache gets connected to an Xgen container,
    # the compound attribute "xgenContainers" gets created. When animation
    # containers gets updated we also need to update the cacheFileName on
    # the Xgen collection.
    compound_name = "xgenContainers"
    if cmds.objExists("{}.{}".format(node, compound_name)):
        import xgenm
        container_amount = cmds.getAttr(
            "{}.{}".format(node, compound_name), size=True
        )
        # loop through all compound children
        for i in range(container_amount):
            attr = "{}.{}[{}].container".format(node, compound_name, i)
            objectset = cmds.listConnections(attr)[0]
            reference_node = cmds.sets(objectset, query=True)[0]
            palettes = cmds.ls(
                cmds.referenceQuery(reference_node, nodes=True),
                type="xgmPalette"
            )
            for palette in palettes:
                for description in xgenm.descriptions(palette):
                    xgenm.setAttr(
                        "cacheFileName",
                        path.replace("\\", "/"),
                        palette,
                        description,
                        "SplinePrimitive"
                    )

        # Refresh UI and viewport.
        de = xgenm.xgGlobal.DescriptionEditor
        de.refresh("Full")


def remove_reference_container(node: str, log: logging.Logger) -> None:
    """Remove the reference of a container and the container itself.

    Args:
        node (str): Container objectSet.
        log (logging.Logger): Logger.

    """
    # Assume asset has been referenced
    members = cmds.sets(node, query=True)
    reference_node = lib.get_reference_node(members, log)
    assert reference_node, ("Imported container not supported; "
                            "container must be referenced.")

    log.info("Removing '%s' from Maya.." % node)

    namespace = cmds.referenceQuery(reference_node, namespace=True)
    fname = cmds.referenceQuery(reference_node, filename=True)
    cmds.file(fname, removeReference=True)

    try:
        cmds.delete(node)

    except ValueError:
        # Already implicitly deleted by Maya upon removing reference
        pass

    try:
        # If container is not automatically cleaned up by May (issue #118)
        cmds.namespace(removeNamespace=namespace,
                       deleteNamespaceContent=True)

    except RuntimeError:
        pass


class ReferenceLoader(Loader):
    """A basic ReferenceLoader for Maya

    This will implement the basic behavior for a loader to inherit from that
    will containerize the reference and will implement the `remove` and
    `update` logic.

    """

    options = [
        NumberDef(
            "count",
            label="Count",
            default=1,
            minimum=1,
            decimals=0,
            tooltip="How many times to load?"
        ),
        NumberDef(
            "offsetX",
            label="Position Offset X",
            decimals=4,
            tooltip="Offset loaded models for easier selection."
        ),
        NumberDef(
            "offsetY",
            label="Position Offset Y",
            decimals=4,
            tooltip="Offset loaded models for easier selection."
        ),
        NumberDef(
            "offsetZ",
            label="Position Offset Z",
            decimals=4,
            tooltip="Offset loaded models for easier selection."
        ),
        BoolDef(
            "attach_to_root",
            label="Group imported asset",
            default=True,
            tooltip=(
                "Should a group be created to encapsulate"
                " imported representation?"
            )
        )
    ]

    def load(
        self,
        context,
        name=None,
        namespace=None,
        options=None
    ):
        path = self.filepath_from_context(context)
        assert os.path.exists(path), "%s does not exist." % path

        custom_group_name, custom_namespace, options = \
            self.get_custom_namespace_and_group(context, options,
                                                "reference_loader")

        count = options.get("count") or 1

        loaded_containers = []
        for c in range(0, count):
            namespace = lib.get_custom_namespace(custom_namespace)
            group_name = "{}:{}".format(
                namespace,
                custom_group_name.format(namespace=namespace)
            )

            options['group_name'] = group_name

            # Offset loaded product
            offset_step = [
                options.get("offsetX") or 0,
                options.get("offsetY") or 0,
                options.get("offsetZ") or 0,
            ]
            if any(offset_step):
                offset = [i * c for i in offset_step]
                options["translate"] = offset

            self.log.info(options)

            self.process_reference(
                context=context,
                name=name,
                namespace=namespace,
                options=options
            )

            # Only containerize if any nodes were loaded by the Loader
            nodes = self[:]
            if not nodes:
                continue

            ref_node = lib.get_reference_node(nodes, self.log)
            container = containerise(
                name=name,
                namespace=namespace,
                nodes=[ref_node],
                context=context,
                loader=self.__class__.__name__
            )
            loaded_containers.append(container)
            c += 1

        return loaded_containers

    def process_reference(self, context, name, namespace, options):
        """To be implemented by subclass"""
        raise NotImplementedError("Must be implemented by subclass")

    def update(self, container, context):
        path = self.filepath_from_context(context)
        project_name = context["project"]["name"]
        update_reference_container(
            container["objectName"],
            path,
            self.prepare_root_value(path, project_name),
            context["representation"],
            project_name,
            self.log,
        )

    def remove(self, container):
        """Remove an existing `container` from Maya scene

        Deprecated; this functionality is replaced by `api.remove()`

        Arguments:
            container (openpype:container-1.0): Which container
                to remove from scene.

        """
        remove_reference_container(container["objectName"], self.log)

    def prepare_root_value(self, file_url, project_name):
        """Replace root value with env var placeholder.

        Use ${AYON_PROJECT_ROOT_WORK} (or any other root) instead of proper
        root value when storing referenced url into a workfile.
        Useful for remote workflows with SiteSync.

        Args:
            file_url (str)
            project_name (dict)
        Returns:
            (str)
        """
        settings = get_project_settings(project_name)
        use_env_var_as_root = settings["maya"]["dirmap"]["use_env_var_as_root"]
        if use_env_var_as_root:
            anatomy = Anatomy(project_name)
            file_url = anatomy.replace_root_with_env_key(file_url, '${{{}}}')

        return file_url

    @classmethod
    def get_representation_name_aliases(cls, representation_name):
        # Allow switching between `ma` and `mb` representations if new
        # version happens to contain only the other representation
        return {
            "ma": ["mb"],
            "mb": ["ma"]
        }.get(representation_name, [])


class MayaLoader(LoaderPlugin):
    """Base class for loader plugins."""

    settings_category = SETTINGS_CATEGORY


class MayaLoadPlugin(LoadPlugin):
    """Base class for Maya load plugins.

    A container is an AYON objectSet, identified by its name. The scene's
        objectSets are listed once for all plugins, see
        'collect_containers'. Each operation is one undo step, see
        'operation_scope'.
    """
    skip_discovery = True
    settings_category = SETTINGS_CATEGORY

    def apply_settings(self, project_settings):
        super().apply_settings(project_settings)
        self.project_settings = project_settings
        self.load_settings = project_settings["maya"]["load"]

    def collect_containers(self) -> list[ContainerItem]:
        data = self.load_context.collection_shared_data
        records_by_loader = data.get("maya_containers")
        if records_by_loader is None:
            records_by_loader = collections.defaultdict(list)
            for record in ls():
                records_by_loader[record.get("loader")].append(record)
            data["maya_containers"] = records_by_loader
        return [
            self.container_from_record(record)
            for record in records_by_loader.get(self.identifier, [])
        ]

    def container_from_record(self, record: dict[str, Any]) -> ContainerItem:
        """Container of an objectSet, as 'parse_container' reads it.

        The record is kept as 'host_record' for inventory actions.
        """
        return ContainerItem(
            load_plugin_identifier=self.identifier,
            scene_identifier=record["objectName"],
            project_name=(
                record.get("project_name")
                or self.load_context.get_project_name()
            ),
            representation_id=record["representation"],
            label=record["name"],
            namespace=record["namespace"],
            version_locked=bool(record.get("version_locked")),
            transient_data={"host_record": record},
        )

    @contextlib.contextmanager
    def operation_scope(self, operation: str):
        # References clear the undo queue anyway, see 'file -reference'
        with lib.undo_chunk(f"AYON {operation}"):
            yield

    def get_create_context(self) -> CreateContext:
        """CreateContext shared by the plugins of the current operation.

        Creating one discovers all creators and publish plugins, so it is
            created once per operation, e.g. for animation instances of
            rigs.
        """
        data = self.load_context.operation_shared_data
        create_context = data.get("create_context")
        if create_context is None:
            create_context = CreateContext(self.load_context.host)
            data["create_context"] = create_context
        return create_context

    def containerise(
        self,
        context: RepresentationContext,
        name: str,
        namespace: str,
        nodes: list[str],
        suffix: str = "CON",
    ) -> ContainerItem:
        """Bundle nodes into a container set of this plugin.

        Returns:
            ContainerItem: Container of the set.

        """
        node = containerise(
            name=name,
            namespace=namespace,
            nodes=nodes,
            context=context.to_legacy_dict(),
            loader=self.identifier,
            suffix=suffix,
        )
        return self.container_from_record(parse_container(node))


class ReferenceLoadPlugin(MayaLoadPlugin):
    """Base class for Maya load plugins that reference a file.

    Subclasses implement 'process_reference'. The base containerises the
        reference, updates it to other files, switches it in place and
        removes it.
    """
    skip_discovery = True
    options = ReferenceLoader.options

    def get_options(self, contexts):
        return list(self.options)

    def get_representation_name_aliases(self, representation_name):
        # Allow switching between `ma` and `mb` representations if new
        # version happens to contain only the other representation
        return {
            "ma": ["mb"],
            "mb": ["ma"]
        }.get(representation_name, [])

    def load(self, item: LoadItem) -> list[ContainerItem]:
        context = item.context
        options = dict(item.options)
        path = self.filepath_from_context(context)
        if not os.path.exists(path):
            raise LoadError(f"{path} does not exist.")

        custom_group_name, custom_namespace, options = (
            get_custom_namespace_and_group(
                self.load_settings["reference_loader"],
                self.get_namespace_template_data(context),
                options,
                "reference_loader",
            )
        )
        containers = []
        for index in range(options.get("count") or 1):
            namespace = lib.get_custom_namespace(custom_namespace)
            options["group_name"] = "{}:{}".format(
                namespace,
                custom_group_name.format(namespace=namespace)
            )

            # Offset loaded product
            offset_step = [
                options.get("offsetX") or 0,
                options.get("offsetY") or 0,
                options.get("offsetZ") or 0,
            ]
            if any(offset_step):
                options["translate"] = [step * index for step in offset_step]

            nodes = self.process_reference(context, namespace, options)
            # Only containerise if any nodes were loaded
            if not nodes:
                continue

            reference_node = lib.get_reference_node(nodes, self.log)
            containers.append(self.containerise(
                context, context.product_name, namespace, [reference_node]
            ))
        return containers

    def process_reference(
        self,
        context: RepresentationContext,
        namespace: str,
        options: dict[str, Any],
    ) -> list[str]:
        """Reference the file of the representation.

        Args:
            context (RepresentationContext): Representation to load.
            namespace (str): Unique namespace for the reference.
            options (dict[str, Any]): Load options with 'group_name', and
                'translate' when the copies are offset.

        Returns:
            list[str]: Created nodes, the reference node included.

        """
        raise NotImplementedError("Must be implemented by subclass")

    def get_namespace_template_data(
        self, context: RepresentationContext
    ) -> dict[str, Any]:
        return get_namespace_template_data(
            context.folder_entity, context.product_entity
        )

    def update(
        self, container: ContainerItem, context: RepresentationContext
    ) -> None:
        path = self.filepath_from_context(context)
        update_reference_container(
            container.scene_identifier,
            path,
            self.prepare_root_value(path, context.project_name),
            context.representation_entity,
            context.project_name,
            self.log,
        )

    def remove(self, container: ContainerItem) -> None:
        remove_reference_container(container.scene_identifier, self.log)

    def switch_batch(self, items):
        results = super().switch_batch(items)
        # Own containers were updated in place by 'update_batch'
        for result in results:
            container, context = result.item
            if (
                result.success
                and container.load_plugin_identifier == self.identifier
            ):
                self.post_switch(container.scene_identifier, context)
        return results

    def switch(
        self, container: ContainerItem, context: RepresentationContext
    ) -> list[ContainerItem]:
        """Take over references in place, so edits on them are kept.

        Containers without a reference are removed and loaded again.
        """
        node = container.scene_identifier
        if lib.get_reference_node(
            lib.get_container_members(node), self.log
        ) is None:
            return super().switch(container, context)

        self.update(container, context)
        self.post_switch(node, context)
        lib.set_attribute(
            node=node, attribute="loader", value=self.identifier
        )
        return [self.container_from_record(parse_container(node))]

    def post_switch(self, node: str, context: RepresentationContext) -> None:
        """Called after a reference was switched in place.

        Args:
            node (str): Container objectSet.
            context (RepresentationContext): Representation switched to.

        """
        pass

    def prepare_root_value(self, file_url: str, project_name: str) -> str:
        """Replace root value with env var placeholder.

        Use ${AYON_PROJECT_ROOT_WORK} (or any other root) instead of proper
        root value when storing referenced url into a workfile.
        Useful for remote workflows with SiteSync.

        Settings and anatomy are queried once per project for an
            operation.

        Args:
            file_url (str): Path to reference.
            project_name (str): Project of the representation.

        Returns:
            str: Path to reference.

        """
        data = self.load_context.operation_shared_data
        key = ("maya_root_anatomy", project_name)
        if key not in data:
            if project_name == self.load_context.get_project_name():
                settings = self.project_settings
            else:
                settings = get_project_settings(project_name)
            anatomy = None
            if settings["maya"]["dirmap"]["use_env_var_as_root"]:
                anatomy = Anatomy(project_name)
            data[key] = anatomy

        anatomy = data[key]
        if anatomy is None:
            return file_url
        return anatomy.replace_root_with_env_key(file_url, "${{{}}}")

    def get_product_base_types(
        self, containers: list[ContainerItem]
    ) -> dict[str, str | None]:
        """Product base type per container id.

        Queries the entities of all containers at once, a few requests per
            project.
        """
        repre_ids_by_project = collections.defaultdict(set)
        for container in containers:
            repre_ids_by_project[container.project_name].add(
                container.representation_id
            )
        product_base_types = {}
        for project_name, repre_ids in repre_ids_by_project.items():
            contexts = self.load_context.get_representation_contexts(
                repre_ids, project_name
            )
            for repre_id, context in contexts.items():
                product_base_types[(project_name, repre_id)] = (
                    context.product_base_type
                )
        return {
            container.id: product_base_types.get(
                (container.project_name, container.representation_id)
            )
            for container in containers
        }


class MayaInstancePlugin(InstancePlugin):
    """Base class for instance publish plugins."""

    settings_category = SETTINGS_CATEGORY
    hosts = ["maya"]


class MayaContextPlugin(ContextPlugin):
    """Base class for context publish plugins."""

    settings_category = SETTINGS_CATEGORY
    hosts = ["maya"]


class CbIdValidatorMixin:
    """Disable the publish plug-in unless the `cbId` workflow is "on".

    Otherwise applies the plug-in settings like ayon-core does for plug-ins
    without an `apply_settings` method.
    """

    @classmethod
    def apply_settings(cls, project_settings):
        if (
            lib.get_cbid_workflow_from_settings(project_settings)
            != lib.CbIdWorkflow.ON
        ):
            cls.enabled = False
            return

        settings = publish.get_plugin_settings(
            plugin=cls, project_settings=project_settings, log=cls.log
        )
        publish.apply_plugin_settings_automatically(
            cls, settings, logger=cls.log
        )


class MayaExtractorPlugin(publish.Extractor):
    """Base class for extract plugins."""

    settings_category = SETTINGS_CATEGORY
    hosts = ["maya"]
