from collections import defaultdict
import inspect

from maya import cmds
import pyblish.api
from ayon_core.pipeline.publish import (
    OptionalPyblishPluginMixin,
    PublishValidationError,
    RepairAction,
    ValidateContentsOrder,
)

import ayon_maya.api.action
from ayon_maya.api import plugin, lib


def remove_namespace(path: str) -> str:
    """Remove namespace from full path.

    Example:
        >>> remove_namespace("|aa:bb:foo|aa:bb:bar|cc:hello|dd:world")
        '|foo|bar|hello|world'

    Arguments:
        path (str): Full node path.

    Returns:
        str: Node path with namespaces removed.
    """
    return "|".join(
        name.rsplit(":", 1)[-1] for name in path.split("|")
    )


class ValidateClashingSiblingNames(plugin.MayaInstancePlugin,
                                   OptionalPyblishPluginMixin):
    """Validate siblings have unique names without namespaces."""

    order = ValidateContentsOrder
    # Families that can be published as an Alembic cache which is loaded
    # through the reference loader. `model` and `vrayproxy.alembic` are
    # extracted by `ExtractAlembic`, `usd` by the Maya USD extractors.
    # Proxy `proxyAbc` caches are excluded because they are loaded through
    # the Redshift/V-Ray proxy plug-ins instead of a reference, and camera
    # Alembic (`ExtractCameraAlembic`) is not covered yet.
    families = [
        "pointcache",
        "animation",
        "model",
        "vrayproxy.alembic",
        "usd",
    ]
    label = "Validate clashing sibling names"
    actions = [
        ayon_maya.api.action.SelectInvalidAction,
        RepairAction,
    ]

    alembic_extractors = (
        "ExtractAlembic",
        "ExtractAnimation",
    )
    usd_extractors = (
        "ExtractMayaUsd",
        "ExtractMayaUsdPointcache",
        "ExtractMayaUsdAnim",
    )

    @staticmethod
    def get_invalid(instance):
        """Return all nodes that have non-unique names with siblings without
        their namespaces.

        Returns:
            list[str]: Non-unique siblings
        """
        stripped_name_to_full_path = defaultdict(set)
        for node in instance:
            stripped_name = remove_namespace(node)
            stripped_name_to_full_path[stripped_name].add(node)

        invalid: "list[str]" = []
        for _stripped_name, nodes in stripped_name_to_full_path.items():
            if len(nodes) > 1:
                invalid.extend(nodes)

        if invalid:
            # We only care about the highest conflicts since child conflicts
            # only occur due to the conflicts higher up anyway
            invalid = lib.get_highest_in_hierarchy(invalid)

        return invalid

    def process(self, instance):
        """Process all the nodes in the instance "objectSet"""
        if not self.is_active(instance.data):
            return

        if "publish_attributes" not in instance.data:
            # This is an instance generated at runtime, for example a USD
            # contribution workflow instance. We will ignore this validation
            self.log.debug("Skipping validation of clashing siblings for"
                           f" '{instance}', because it is a runtime instance"
                           " (has no publish attributes)")
            return

        if not self.requires_unique_sibling_names(instance):
            return

        invalid = self.get_invalid(instance)
        if invalid:

            report_list = "\n".join(f"- {node}" for node in sorted(invalid))

            raise PublishValidationError(
                "With namespaces removed there are conflicting sibling names "
                "that are not unique:\n"
                f"{report_list}",
                description=self.get_description())

    def requires_unique_sibling_names(self, instance) -> bool:
        """Return whether unique sibling names are required for instance.

        An Alembic cache always requires unique sibling names, a USD
        export only when it strips namespaces.

        Nodes inside a referenced Alembic cache are read-only, so names
        can not be corrected after loading. On top of that the Alembic
        importer discards the namespaces stored in the cache and Maya
        renumbers clashing sibling names in load order. Therefore the
        loaded names are the namespace-stripped names whether or not the
        export stripped namespaces, and a clash leads to unstable node
        names between updates (see ayon-maya#47).

        USD prim names never carry Maya namespaces, so a clash there can
        only occur when the export strips namespaces.

        Args:
            instance (Instance): The pyblish instance.

        Returns:
            bool: Whether unique sibling names are required.
        """
        publish_attributes = instance.data.get("publish_attributes", {})
        publish_plugins = (
            instance.context.data["create_context"].publish_plugins
        )
        plugins_by_name = {
            plugin.__name__: plugin for plugin in publish_plugins
        }

        for plugin_name in self.alembic_extractors:
            if self._get_active_extractor(
                instance, plugins_by_name, publish_attributes, plugin_name
            ):
                return True

        for plugin_name in self.usd_extractors:
            extractor = self._get_active_extractor(
                instance, plugins_by_name, publish_attributes, plugin_name
            )
            if extractor and self._strips_namespaces(
                publish_attributes, plugin_name, extractor
            ):
                return True

        return False

    def _strips_namespaces(
        self, publish_attributes, plugin_name, extractor
    ) -> bool:
        """Return whether the extractor strips namespaces on export.

        Args:
            publish_attributes (dict): Instance publish attributes.
            plugin_name (str): Name of the extractor plug-in.
            extractor (type): The extractor plug-in class.

        Returns:
            bool: Whether namespaces are stripped.
        """
        plugin_attributes = publish_attributes.get(plugin_name, {})
        default = getattr(extractor, "stripNamespaces", False)
        return plugin_attributes.get("stripNamespaces", default)

    def _get_active_extractor(
        self, instance, plugins_by_name, publish_attributes, plugin_name
    ):
        """Return the plug-in if it is active for the instance, else None."""
        plugin = plugins_by_name.get(plugin_name)
        if not plugin:
            self.log.debug(f"Plugin {plugin_name} not found. "
                           "It may be disabled in settings")
            return None

        # Check if plug-in is globally enabled
        if not getattr(plugin, "enabled", True):
            self.log.debug(f"Plugin {plugin_name} is disabled. "
                           "It is disabled in settings")
            return None

        # Check per-instance active state for optional plug-ins
        default_active = getattr(plugin, "active", True)
        active_for_instance = publish_attributes.get(
            plugin_name, {}
        ).get("active", default_active)
        if not active_for_instance:
            self.log.debug(
                f"Plugin {plugin_name} is disabled for this instance.")
            return None

        # Check if the instance, according to pyblish is a match for the
        # plug-in. This may e.g. be excluded due to different families
        # or matching algorithm (e.g. ExtractMultiverseUsdAnim uses
        # `pyblish.api.Subset`
        if not pyblish.api.instances_by_plugin([instance], plugin):
            self.log.debug(
                f"Plugin {plugin_name} does not match for this instance.")
            return None

        return plugin

    @classmethod
    def repair(cls, instance):
        """Rename clashing siblings by prefixing their short name with their
        namespace so they stay unique even when namespaces are stripped."""
        invalid = cls.get_invalid(instance)
        if not invalid:
            return

        used_stripped_names = {
            remove_namespace(node) for node in instance
        }

        # Rename deepest nodes first so parent renames never invalidate
        # remaining paths.
        for node in sorted(
            invalid, key=lambda path: path.count("|"), reverse=True
        ):
            if not cmds.objExists(node):
                continue

            if cmds.referenceQuery(node, isNodeReferenced=True):
                cls.log.warning(
                    f"Skipping referenced node (cannot rename): {node}"
                )
                continue

            if cmds.lockNode(node, query=True, lock=True)[0]:
                cls.log.warning(
                    f"Skipping locked node (cannot rename): {node}"
                )
                continue

            parent, _, leaf = node.rpartition("|")
            namespace, _, short_name = leaf.rpartition(":")
            if not namespace:
                continue

            prefix = namespace.replace(":", "_").rstrip("_")
            suffix = short_name.lstrip("_")
            base_name = f"{prefix}_{suffix}" if suffix else prefix

            parent_stripped = remove_namespace(parent)
            new_short_name = base_name
            index = 1
            while f"{parent_stripped}|{new_short_name}" in used_stripped_names:
                new_short_name = f"{base_name}_{index}"
                index += 1

            new_name = f"{namespace}:{new_short_name}"
            cls.log.info(f"Renaming clashing node '{node}' -> '{new_name}'")
            cmds.rename(node, new_name)
            used_stripped_names.add(f"{parent_stripped}|{new_short_name}")

    def get_description(self):
        return inspect.cleandoc("""
            ### Clashing sibling names

            Sibling nodes are found whose names are not unique once their
            namespaces are removed, e.g. `hero_01_:_GRP` and `hero_02_:_GRP`
            under the same parent.

            Maya's Alembic importer discards the namespaces stored in an
            Alembic cache when the cache is *referenced* and then renumbers
            clashing sibling names (`_GRP`, `_GRP1`, `_GRP2`) in load order.
            That makes the node names unstable between versions and can break
            existing reference edits, so the cache can not be loaded
            reliably.

            To resolve this, rename the conflicting nodes so that they are
            unique without their namespace (e.g. rename `hero_01_:_GRP` to
            `hero_01_GRP`), or restructure the hierarchy so that nodes
            sharing a parent do not have the same name.

            Note: disabling 'strip namespaces' on the export does not
            resolve this, because Maya discards the namespaces when
            referencing the cache regardless.
        """)
