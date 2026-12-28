from __future__ import annotations
import collections
import json
import math
import os
import uuid
import attr
from typing import Any, TYPE_CHECKING

import ayon_api
from ayon_core.pipeline import (
    registered_host,
    OptionalPyblishPluginMixin,
)
from ayon_maya.api import plugin
from ayon_maya.api.lib import (
    get_highest_in_hierarchy,
    get_container_members,
    get_all_children,
    maintained_time,
)
from maya import cmds
from maya.api import OpenMaya as om

if TYPE_CHECKING:
    import pyblish.api


BASIS_MATRIX = [
    [1., 0., 0., 0.],
    [0., 1., 0., 0.],
    [0., 0., 1., 0.],
    [0., 0., 0., 1.]
]


@attr.define
class Container:
    """AYON Container data of a loaded representation"""
    objectName: str
    namespace: str
    representation: str
    project_name: str
    loader: str
    members: list[str]

    def __hash__(self):
        # container node is always unique in the scene
        return hash(self.objectName)


@attr.define
class ContainerInfo:
    """Resolved AYON entities for a loaded container."""
    container: Container
    product_entity: dict[str, Any]
    representation_entity: dict[str, Any]


@attr.define
class LayoutElement:
    """Single element representing a loaded container in the layout.json"""
    # Loaded representation
    product_base_type: str
    instance_name: str
    project_name: str
    representation: str
    version: str
    extension: str
    host: list[str]
    loader: str

    # Transformation
    transform_matrix: list[list[float]]
    basis: list[list[float]]
    rotation: dict

    # Child object transformations by object name
    object_transform: list[dict[str, list[list[float]]]] = attr.field(
        factory=list
    )

    # Sample frame for layout extraction
    sample_frame: int | None = None


def is_valid_uuid(value) -> bool:
    """Return whether value is a valid UUID"""
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


def convert_matrix_to_4x4_list(
        value) -> list[list[float]]:
    """Convert matrix or flat list to 4x4 matrix list
    Example:
        >>> convert_matrix_to_4x4_list(om.MMatrix())
        [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]
        >>> convert_matrix_to_4x4_list(
        ... [1, 0, 0, 0,
        ...  0, 1, 0, 0,
        ...  0, 0, 1, 0,
        ...  0, 0, 0, 1]
        ... )
        [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]
    """
    result = []
    value = list(value)
    for i in range(0, len(value), 4):
        result.append(list(value[i:i + 4]))
    return result


class ExtractLayout(plugin.MayaExtractorPlugin,
                    OptionalPyblishPluginMixin):
    """Extract a layout."""

    label = "Extract Layout"
    families = ["layout"]

    def process(self, instance: pyblish.api.Instance):
        if not self.is_active(instance.data):
            return
        self.log.debug("Performing layout extraction..")
        allow_obj_transforms: bool = instance.data.get(
            "allowObjectTransforms",
            False
        )
        # Sample at the start frame of the folder by default so the published
        # layout is deterministic. Sampling at the playhead is an explicit
        # opt-out ("Sample at Playhead") for legacy behaviour.
        sample_frame = None
        if not instance.data.get("sampleAtPlayhead", False):
            sample_frame = int(instance.context.data.get("frameStart", 1))
            self.log.info(
                "Sampling layout transforms at frame %s", sample_frame
            )
        # Get all containers from the scene and their members so from the
        # layout instance members we can find what containers we have inside
        # the layout that we want to publish.
        host = registered_host()
        current_project_name: str = instance.context.data["projectName"]

        # Get containers, but ignore containers with invalid representation ids
        scene_containers: list[Container] = []
        for container in host.get_containers():
            if not is_valid_uuid(container.get("representation")):
                continue

            container_members = get_container_members(
                container,
                include_reference_associated_nodes=True
            )

            scene_containers.append(Container(
                objectName=container["objectName"],
                namespace=container["namespace"],
                representation=container["representation"],
                project_name=(
                    container.get("project_name") or current_project_name
                ),
                loader=container["loader"],
                members=container_members
            ))

        node_to_scene_container: dict[str, Container] = {}
        for scene_container in scene_containers:
            for container_member in scene_container.members:
                node_to_scene_container[container_member] = scene_container

        # Find all unique included containers from the layout instance members
        instance_set_members: list[str] = instance.data["setMembers"]
        included_containers: set[Container] = set()
        for node in instance_set_members:
            container = node_to_scene_container.get(node)
            if container:
                included_containers.add(container)

        # Include recursively children of LayoutLoader containers
        included_containers = self.include_layout_loader_children(
            included_containers, node_to_scene_container
        )

        container_infos = self._query_container_entities(included_containers)

        # Process each container found in the layout instance
        elements: list[LayoutElement] = []
        with maintained_time():
            if sample_frame is not None:
                cmds.currentTime(sample_frame)
            for info in container_infos:
                element = self.get_container_element(
                    container=info.container,
                    representation=info.representation_entity,
                    product_entity=info.product_entity,
                    allow_obj_transforms=allow_obj_transforms,
                    sample_frame=sample_frame,
                )
                self.log.debug("Layout element collected: %s", element)
                elements.append(element)

        # Sort by instance name
        elements = sorted(elements, key=lambda x: x.instance_name)
        json_data = self._convert_layout_data(elements)

        # Define extract output file path
        stagingdir = self.staging_dir(instance)
        json_filename = f"{instance.name}.json"
        json_path = os.path.join(stagingdir, json_filename)
        with open(json_path, "w") as file:
            json.dump(json_data, fp=file, indent=2)

        json_representation = {
            "name": "json",
            "ext": "json",
            "files": json_filename,
            "stagingDir": stagingdir,
        }
        instance.data.setdefault("representations", []).append(
            json_representation
        )

        self.log.debug("Extracted instance '%s' to: %s",
                       instance.name, json_representation)

    def _query_container_entities(
        self,
        containers: set[Container],
    ) -> list[ContainerInfo]:
        """Query representations, versions, and products once per project."""
        containers_by_project_name: dict[str, list[Container]] = (
            collections.defaultdict(list)
        )
        for container in containers:
            containers_by_project_name[container.project_name].append(
                container
            )

        container_infos: list[ContainerInfo] = []
        for project_name, project_containers in (
            containers_by_project_name.items()
        ):
            representation_ids = {
                container.representation for container in project_containers
            }
            representations_by_id = {
                repre["id"]: repre
                for repre in ayon_api.get_representations(
                    project_name,
                    representation_ids=representation_ids,
                    fields={"id", "versionId", "context", "name"},
                )
            }
            version_ids = {
                repre["versionId"] for repre in representations_by_id.values()
            }
            product_id_by_version_id: dict[str, str] = {}
            if version_ids:
                product_id_by_version_id = {
                    version["id"]: version["productId"]
                    for version in ayon_api.get_versions(
                        project_name,
                        version_ids=version_ids,
                        fields={"id", "productId"},
                    )
                }

            product_ids = set(product_id_by_version_id.values())
            products_by_id: dict[str, dict[str, Any]] = {}
            if product_ids:
                products_by_id = {
                    product["id"]: product
                    for product in ayon_api.get_products(
                        project_name,
                        product_ids=product_ids,
                    )
                }

            for container in project_containers:
                representation = representations_by_id.get(
                    container.representation
                )
                if not representation:
                    self.log.warning(
                        "Representation not found in project"
                        f" '{container.project_name}'"
                        f" for container: {container}"
                    )
                    continue

                product_id = product_id_by_version_id.get(
                    representation["versionId"]
                )
                product_entity = (
                    products_by_id.get(product_id) if product_id else None
                )
                if not product_entity:
                    self.log.warning(
                        "Product not found in project"
                        f" '{container.project_name}'"
                        f" for container: {container}"
                    )
                    continue

                container_infos.append(ContainerInfo(
                    container=container,
                    product_entity=product_entity,
                    representation_entity=representation,
                ))

        return container_infos

    def include_layout_loader_children(
        self,
        containers: set[Container],
        node_to_scene_containers: dict[str, Container]
    ) -> set[Container]:
        """Include children containers of LayoutLoader containers
        recursively.

        Args:
            containers (set[Container]): Set of containers to process
            node_to_scene_containers (dict[str, Container]): Mapping of node to
                container in the scene

        Returns:
            set[Container]: Updated set of containers including children
        """
        all_containers_set = set(containers)
        for container in containers:
            if container.loader == "LayoutLoader":
                child_containers = set()
                for member in container.members:
                    child_containers.add(node_to_scene_containers.get(member))
                child_containers.discard(None)
                all_containers_set.update(child_containers)
                all_containers_set.update(
                    self.include_layout_loader_children(
                        child_containers,
                        node_to_scene_containers
                    )
                )
        return all_containers_set

    def get_container_element(
        self,
        container: Container,
        representation: dict[str, Any],
        product_entity: dict[str, Any],
        allow_obj_transforms: bool,
        sample_frame: int | None = None,
    ) -> LayoutElement:
        """Get layout element data from the container root."""

        container_root = self.get_container_root(container)
        product_base_type = product_entity.get("productBaseType")
        if not product_base_type:
            product_base_type = product_entity["productType"]

        repre_context = representation["context"]

        # Get transformation data
        local_matrix = cmds.xform(container_root, query=True, matrix=True)
        local_rotation = cmds.xform(
            container_root, query=True, rotation=True, euler=True
        )
        transform_matrix = self.create_transformation_matrix(local_matrix,
                                                             local_rotation)
        rotation = {
            "x": local_rotation[0],
            "y": local_rotation[1],
            "z": local_rotation[2]
        }

        element = LayoutElement(
            product_base_type=product_base_type,
            instance_name=container.namespace,
            project_name=container.project_name,
            representation=representation["id"],
            version=representation["versionId"],
            extension=repre_context["ext"],
            host=self.hosts,
            loader=container.loader,
            transform_matrix=transform_matrix,
            basis=BASIS_MATRIX,
            rotation=rotation,
            sample_frame=sample_frame,
        )
        if allow_obj_transforms:
            child_transforms = cmds.ls(
                get_all_children(
                    [container_root],
                    ignore_intermediate_objects=True
                ),
                type="transform",
                long=True
            )
            for child_transform in child_transforms:
                element.object_transform.append(
                    self.get_child_transform_matrix(
                        child_transform
                    )
                )
        return element

    def get_container_root(self, container):
        """Get the root transform from a given Container.

        Args:
            container (Container): Ayon loaded container

        Returns:
            str: container's root transform node
        """
        transforms = cmds.ls(container.members,
                             transforms=True,
                             references=False)
        roots = get_highest_in_hierarchy(transforms)
        if roots:
            root = roots[0].split("|")[1]
            return root

    def create_transformation_matrix(self, local_matrix, local_rotation):
        matrix = om.MMatrix(local_matrix)
        matrix = self.convert_transformation_matrix(matrix, local_rotation)
        return convert_matrix_to_4x4_list(matrix)

    def convert_transformation_matrix(
            self,
            transform_mm: om.MMatrix,
            rotation: list
    ) -> om.MMatrix:
        """Convert matrix to list of transformation matrix for Unreal Engine
        fbx asset import.

        Args:
            transform_mm (om.MMatrix): Local Matrix for the asset
            rotation (list): Rotations of the asset

        Returns:
            om.MMatrix: Converted transformation matrix of the asset
        """
        convert_transform = om.MTransformationMatrix(transform_mm)
        convert_translation = convert_transform.translation(om.MSpace.kWorld)
        convert_translation = om.MVector(
            convert_translation.x,
            convert_translation.z,
            convert_translation.y
        )
        convert_scale = convert_transform.scale(om.MSpace.kWorld)
        convert_transform.setTranslation(convert_translation, om.MSpace.kWorld)
        converted_rotation = om.MEulerRotation(
            math.radians(rotation[0]),
            math.radians(rotation[2]),
            math.radians(rotation[1])
        )
        convert_transform.setRotation(converted_rotation)
        convert_transform.setScale(
            [
                convert_scale[0],
                convert_scale[2],
                convert_scale[1]
            ],
            om.MSpace.kWorld)

        return convert_transform.asMatrix()

    def get_child_transform_matrix(self, child_transform: str):
        """Parse transform data of the container objects.
        Args:
            child_transform (str): transform node.
        Returns:
            dict: transform data of the transform object
        """
        local_matrix = cmds.xform(child_transform, query=True, matrix=True)
        local_rotation = cmds.xform(child_transform, query=True, rotation=True)
        transform_matrix = self.create_transformation_matrix(
            local_matrix,
            local_rotation
        )
        child_transform_name = child_transform.rsplit(":", 1)[-1]
        return {
            child_transform_name: transform_matrix
        }

    def _convert_layout_data(
        self,
        elements: list[LayoutElement],
    ) -> list[dict]:
        """Convert layout elements to JSON serializable data.

        Args:
            elements (list[LayoutElement]): List of layout elements.

        Returns:
            list[dict]: List of JSON serializable layout element data.
        """
        json_data = []
        for element in elements:
            data = attr.asdict(element)
            if data.get("sample_frame") is None:
                data.pop("sample_frame", None)
            json_data.append(data)
        return json_data
