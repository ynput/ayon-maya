from __future__ import annotations
import math
import json
import collections
from typing import Any, Optional

import ayon_api
from ayon_maya.api import plugin
from ayon_maya.api.lib import (
    unique_namespace,
    get_container_members,
    get_highest_in_hierarchy,
    set_attribute,
)
from ayon_core.pipeline.load import (
    ContainerItem,
    LoadItem,
    RepresentationContext,
    get_representation_contexts,
)
from maya import cmds
from maya.api import OpenMaya as om


class LayoutLoader(plugin.MayaLoadPlugin):
    """Layout Loader (json)

    Elements are loaded with the load plugins of the current load context,
        one batch per load plugin.
    """

    product_base_types = {"layout"}
    representations = {"*"}
    extensions = {"json"}

    label = "Load Layout"
    order = -10
    icon = {"type": "awesome-font", "name": "code-fork", "color": "orange"}

    # For JSON elements where we don't know what representation
    # to use, prefer to load the representation in this order.
    repre_order_by_name: dict[str, int] = {
        key: i for i, key in enumerate([
            "fbx", "abc", "usd", "vdb", "ma"
        ])
    }

    def _get_repre_contexts_by_version_id(
        self,
        data: list[dict[str, Any]],
        context: RepresentationContext,
    ) -> dict[str, list[RepresentationContext]]:
        """Fetch all representation contexts for all version ids in data
        at once per project - as optimal query.

        Elements without a project name (older layouts) are looked up in
        the project of the layout itself.
        """
        current_project_name: str = context.project_name
        version_ids_by_project_name: dict[str, set[str]] = (
            collections.defaultdict(set)
        )
        for element in data:
            version_id = element.get("version")
            if not version_id:
                continue
            project_name = element.get("project_name") or current_project_name
            version_ids_by_project_name[project_name].add(version_id)

        output = collections.defaultdict(list)
        for project_name, version_ids in version_ids_by_project_name.items():
            repre_entities = ayon_api.get_representations(
                project_name,
                version_ids=version_ids
            )
            repre_contexts = get_representation_contexts(
                project_name,
                repre_entities
            )
            for repre_context in repre_contexts.values():
                version_id = repre_context["version"]["id"]
                output[version_id].append(
                    RepresentationContext.from_legacy_dict(repre_context)
                )
        return dict(output)

    def get_container_root(self, container, element):
        """Get the container root and check with the
        namespace of the root aligning to the instance_name
        from element.
        If it does not match, the instance_name from the element
        is set to the namespace of the container root.

        Args:
            container (str): container node name.
            element (dict[str, Any]): element data from layout json

        Returns:
            str: container root dag node.
        """
        # TODO: Improve this logic to support multiples of same asset
        #  and to avoid bugs with containers getting renamed by artists
        # Get the highest root node from the loaded container
        members = get_container_members(
            container,
            include_reference_associated_nodes=True
        )
        roots = get_highest_in_hierarchy(members)

        # Assume only one root for a loaded container, use the first one.
        root = next(iter(roots), None)
        if not root:
            raise RuntimeError(
                f"Unable to find asset root for container: {container}"
            )

        # For loading multiple layouts with the same namespaces
        # Once namespace is already found, it would be replaced
        # by new namespace but still applies the correct
        # transformation data
        element["instance_name"] = cmds.getAttr(f"{container}.namespace")
        return root

    @staticmethod
    def _get_loader_name(product_base_type: str) -> Optional[str]:
        if product_base_type in {
            "rig", "model", "camera",
            "animation", "staticMesh",
            "skeletalMesh"
        }:
            return "ReferenceLoader"
        return None

    def _load_elements(
        self,
        elements: list[dict[str, Any]],
        repre_contexts_by_version_id: dict[str, list[RepresentationContext]],
    ) -> list[str]:
        """Load elements from a layout JSON file.

        Each element specifies a version of which the first representation
            compatible with the element's load plugin is loaded. Elements
            are loaded in one batch per load plugin.

        Returns:
            list[str]: Container nodes of the loaded elements.

        """
        items_by_identifier = collections.defaultdict(list)
        for element in elements:
            found = self._get_element_load_item(
                element, repre_contexts_by_version_id
            )
            if found is not None:
                identifier, item = found
                items_by_identifier[identifier].append((element, item))

        containers: list[str] = []
        for identifier, element_items in items_by_identifier.items():
            result = self.load_context.load_representations(
                identifier, [item for _, item in element_items]
            )
            for (element, _), item_result in zip(
                element_items, result.items
            ):
                if not item_result.success:
                    self.log.error(
                        f"Failed to load element {element}:"
                        f" {item_result.error}"
                    )
                    continue
                element_containers = [
                    container.scene_identifier
                    for container in item_result.containers
                ]
                # Legacy loaders return their container nodes
                legacy_result = item_result.legacy_result
                if isinstance(legacy_result, str):
                    element_containers.append(legacy_result)
                elif isinstance(legacy_result, list):
                    element_containers.extend(legacy_result)

                # Move the container root node
                for container in element_containers:
                    self.set_transformation(container, element)
                containers.extend(element_containers)
        return containers

    def _get_element_load_item(
        self,
        element: dict[str, Any],
        repre_contexts_by_version_id: dict[str, list[RepresentationContext]],
    ) -> tuple[str, LoadItem] | None:
        """Load plugin identifier and representation to load an element.

        Returns:
            tuple[str, LoadItem] | None: Load plugin identifier and item, or
                None when the element can't be loaded.

        """
        version_id = element.get("version")
        if not version_id:
            self.log.warning(
                f"No version id found in element: {element}")
            return None

        repre_contexts = repre_contexts_by_version_id.get(version_id, [])
        if not repre_contexts:
            self.log.error(
                "No representations found for version id:"
                f" {version_id}")
            return None

        def _sort_by_preferred_order(
            _repre_context: RepresentationContext
        ) -> int:
            return self.repre_order_by_name.get(
                _repre_context.representation_name,
                len(self.repre_order_by_name) + 1
            )

        repre_contexts = sorted(repre_contexts, key=_sort_by_preferred_order)

        # Get preferred loader
        loader_name: Optional[str] = element.get("loader")
        if not loader_name:
            product_base_type = element.get("product_base_type")
            if not product_base_type:
                # Backwards compatibility
                product_base_type = element.get("product_type")
                if not product_base_type:
                    product_base_type = element.get("family")
            loader_name = self._get_loader_name(product_base_type)

        load_plugin = self.load_context.get_plugin(loader_name or "")
        if load_plugin is None:
            self.log.error(
                f"No valid loader '{loader_name}' found for: {element}"
            )
            return None

        # Find a matching representation for the loader among
        # the ordered representations of the version
        # TODO: We should actually figure out from the published data what
        #   representation is actually preferred instead of guessing
        #   a first entry that is compatible with the loader
        for repre_context in repre_contexts:
            if load_plugin.is_representation_compatible(repre_context):
                return loader_name, LoadItem(
                    repre_context, namespace=element.get("instance_name")
                )

        self.log.error(
            f"Loader '{loader_name}' does not support"
            f" representations: "
            f"{[c.representation_name for c in repre_contexts]}"
        )
        return None

    def set_transformation(self, container: str, element: dict[str, Any]):
        """Transform objects in the loaded container.

        1. Transform the root of the loaded container using the element's
           transform matrix.
        2. For object transformation in element `object_transform` data
           apply transformation overrides to children nodes.
        """
        container_root = self.get_container_root(container, element)

        if "unreal" in element.get("host", []):
            # Special behavior for Unreal import
            transform = element["transform"]
            self._set_transformation(container_root, transform)
            return

        transform = element["transform_matrix"]
        # flatten matrix to a list
        maya_transform_matrix: list[float] = [
            element for row in transform for element in row
        ]
        self._set_transformation_by_matrix(container_root,
                                           maya_transform_matrix)

        instance_name = element["instance_name"]
        for object_data in element.get("object_transform", []):
            for obj_name, transform_matrix in object_data.items():
                expected_name: str = f"{instance_name}:{obj_name}"
                obj_transforms = cmds.ls(
                    expected_name,
                    type="transform",
                    long=True
                )
                if not obj_transforms:
                    self.log.warning(
                        f"No transforms found for: {expected_name}"
                    )
                    continue
                if len(obj_transforms) > 1:
                    self.log.warning(
                        f"Multiple transforms found for {expected_name}. "
                        "Using the first one instead."
                    )
                    continue
                obj_root = obj_transforms[0]
                # flatten matrix to a list
                maya_transform_matrix: list[float] = [
                    element for row in transform_matrix for element in row
                ]
                self._set_transformation_by_matrix(
                    obj_root,
                    maya_transform_matrix
                )

    def _set_transformation(self, node: str, transform: dict):
        translation = [
            transform["translation"]["x"],
            transform["translation"]["z"],
            transform["translation"]["y"]
            ]

        rotation = [
            math.degrees(transform["rotation"]["x"]),
            -math.degrees(transform["rotation"]["z"]),
            math.degrees(transform["rotation"]["y"]),
        ]
        scale = [
            transform["scale"]["x"],
            transform["scale"]["z"],
            transform["scale"]["y"]
        ]
        cmds.xform(
            node,
            translation=translation,
            rotation=rotation,
            scale=scale
        )

    def _set_transformation_by_matrix(self, node: str, transform: list[float]):
        """Set transformation with transform matrix and rotation data
        for the imported asset.

        Args:
            node (str): Transform node name
            transform (list[float]): Transformations of the asset
        """
        transform_mm = om.MMatrix(transform)
        convert_transform = om.MTransformationMatrix(transform_mm)
        convert_translation = convert_transform.translation(om.MSpace.kWorld)
        convert_scale = convert_transform.scale(om.MSpace.kWorld)
        convert_rotation = convert_transform.rotation()
        rotation_degrees = [om.MAngle(convert_rotation.x).asDegrees(),
                            om.MAngle(convert_rotation.z).asDegrees(),
                            om.MAngle(convert_rotation.y).asDegrees()]
        translation = [
            convert_translation.x,
            convert_translation.z,
            convert_translation.y
        ]
        cmds.xform(
            node,
            translation=translation,
            rotation=rotation_degrees,
            scale=[convert_scale[0], convert_scale[2], convert_scale[1]]
        )

    def _read_layout(
        self, context: RepresentationContext
    ) -> list[dict[str, Any]]:
        path = self.filepath_from_context(context)
        self.log.info(f">>> loading json [ {path} ]")
        with open(path, "r") as fp:
            return json.load(fp)

    def load(self, item: LoadItem) -> list[ContainerItem]:
        context = item.context
        data = self._read_layout(context)

        # get the list of representations by using version id
        repre_contexts_by_version_id = self._get_repre_contexts_by_version_id(
            data, context
        )
        containers = self._load_elements(data, repre_contexts_by_version_id)

        folder_name = context.folder_entity["name"]
        namespace = unique_namespace(
            folder_name + "_",
            prefix="_" if folder_name[0].isdigit() else "",
            suffix="_",
        )
        return [self.containerise(
            context, context.product_name, namespace, containers
        )]

    def update(
        self, container: ContainerItem, context: RepresentationContext
    ) -> None:
        data = self._read_layout(context)

        container_node: str = container.scene_identifier

        # On load, we collected the loaded containers into
        # the layout container, to update existing containers we match
        # them by those container node names.
        member_containers = get_container_members(container_node)

        new_elements = []
        for element in data:
            # Find a matching container node among the members
            # TODO: Make this lookup more reliable than just
            #  checking the container node name.
            instance_name: str = element.get("instance_name")
            update_containers: list[str] = [
                node for node in member_containers
                if instance_name in node
            ]
            # Update existing elements
            for update_container in update_containers:
                self.set_transformation(update_container, element)
            if not update_containers:
                new_elements.append(element)

        if new_elements:
            # Load new elements and add them to container
            repre_contexts_by_version_id = (
                self._get_repre_contexts_by_version_id(new_elements, context)
            )
            loaded_containers = self._load_elements(
                new_elements, repre_contexts_by_version_id
            )
            if loaded_containers:
                cmds.sets(loaded_containers, add=container_node)

        # Update metadata
        for key, value in [
            ("representation", context.representation_id),
            ("project_name", context.project_name),
        ]:
            set_attribute(key, value, container_node)

    def remove(self, container: ContainerItem) -> None:
        container_node: str = container.scene_identifier
        members = set(cmds.sets(container_node, query=True) or [])

        # Remove the loaded elements through their own load plugins
        elements = [
            element
            for element in self.load_context.get_containers().values()
            if element.scene_identifier in members
        ]
        result = self.load_context.remove_containers(elements)
        for item_result in result.errors:
            self.log.warning(
                f"Failed to remove {item_result.item.scene_identifier}:"
                f" {item_result.error}"
            )

        # Maya deletes sets that became empty, e.g. the container itself
        nodes = cmds.ls([container_node, *members])
        if nodes:
            cmds.lockNode(nodes, lock=False)
            cmds.delete(nodes)
        # Clean up the namespace
        try:
            cmds.namespace(
                removeNamespace=container.namespace,
                deleteNamespaceContent=True)
        except RuntimeError:
            pass
