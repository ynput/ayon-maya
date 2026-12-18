from __future__ import annotations

import maya.cmds as cmds
from ayon_core.pipeline.load import (
    ContainerItem,
    LoadItem,
    LoadItemResult,
    RepresentationContext,
)
from ayon_maya.api import plugin
from ayon_maya.api.lib import set_attribute, unique_namespace
from ayon_maya.api.plugin import get_load_color_for_product_base_type


class GpuCacheLoader(plugin.MayaLoadPlugin):
    """Load Alembic as gpuCache"""

    product_base_types = {"model", "animation", "proxyAbc", "pointcache"}
    representations = {"*"}
    extensions = {"abc"}

    label = "Load Gpu Cache"
    order = -5
    icon = {"type": "awesome-font", "name": "fa.code-fork", "color": "orange"}

    def apply_settings(self, project_settings):
        super().apply_settings(project_settings)
        self.outliner_color = get_load_color_for_product_base_type(
            "model", project_settings
        )

    def load(self, items: list[LoadItem]) -> list[LoadItemResult]:
        cmds.loadPlugin("gpuCache", quiet=True)
        return super().load(items)

    def _load_representation(self, item: LoadItem) -> list[ContainerItem]:
        context = item.context
        name = context.product_name
        folder_name = context.folder_entity["name"]
        namespace = unique_namespace(
            folder_name + "_",
            prefix="_" if folder_name[0].isdigit() else "",
            suffix="_",
        )

        # Root group
        label = "{}:{}".format(namespace, name)
        root = cmds.group(name=label, empty=True)
        if self.outliner_color is not None:
            red, green, blue = self.outliner_color
            cmds.setAttr(root + ".useOutlinerColor", 1)
            cmds.setAttr(root + ".outlinerColor", red, green, blue)

        # Create transform with shape
        transform_name = label + "_GPU"
        transform = cmds.createNode("transform", name=transform_name,
                                    parent=root)
        cache = cmds.createNode("gpuCache",
                                parent=transform,
                                name="{0}Shape".format(transform_name))

        # Set the cache filepath
        path = self.filepath_from_context(context)
        cmds.setAttr(cache + '.cacheFileName', path, type="string")
        cmds.setAttr(cache + '.cacheGeomPath', "|", type="string")    # root
        if cmds.attributeQuery("aiNamespace", node=cache, exists=True):
            # Set Arnold namespace attribute to ensure shaders are loaded
            # uniquely when a gpu cache is loaded multiple times
            cmds.setAttr(cache + '.aiNamespace', namespace, type="string")

        # Lock parenting of the transform and cache
        cmds.lockNode([transform, cache], lock=True)

        return [self.containerise(
            context, name, namespace, [root, transform, cache]
        )]

    def _update_container(
        self, container: ContainerItem, context: RepresentationContext
    ) -> None:
        node = container.scene_identifier
        path = self.filepath_from_context(context)

        members = cmds.sets(node, query=True)
        caches = cmds.ls(members, type="gpuCache", long=True)
        assert len(caches) == 1, "This is a bug"
        for cache in caches:
            cmds.setAttr(cache + ".cacheFileName", path, type="string")

        set_attribute("representation", context.representation_id, node)
        set_attribute("project_name", context.project_name, node)

    def remove(
        self, containers: list[ContainerItem]
    ) -> list[LoadItemResult]:
        results = []
        nodes = []
        namespaces = set()
        for container in containers:
            node = container.scene_identifier
            if not cmds.objExists(node):
                results.append(LoadItemResult(
                    container, error=f"Container '{node}' not found"
                ))
                continue
            nodes.extend(cmds.sets(node, query=True) or [])
            nodes.append(node)
            namespaces.add(container.namespace)
            results.append(LoadItemResult(container))

        if nodes:
            cmds.lockNode(nodes, lock=False)
            cmds.delete(nodes)
        for namespace in namespaces:
            try:
                cmds.namespace(
                    removeNamespace=namespace,
                    deleteNamespaceContent=True,
                )
            except RuntimeError:
                pass
        return results
