import maya.cmds as cmds
from ayon_core.settings import get_project_settings
from ayon_maya.api.lib import set_attribute
from ayon_maya.api.pipeline import imprint_container
from ayon_maya.api import plugin
from ayon_maya.api.plugin import get_load_color_for_product_base_type


class GpuCacheLoader(plugin.Loader):
    """Load Alembic as gpuCache"""

    product_base_types = {"model", "animation", "proxyAbc", "pointcache"}
    product_types = product_base_types
    representations = {"*"}
    extensions = {"abc"}

    label = "Load Gpu Cache"
    order = -5
    icon = "code-fork"
    color = "orange"

    def load(self, context, name, namespace, data):
        folder_name = context["folder"]["name"]

        cmds.loadPlugin("gpuCache", quiet=True)

        # Create GPU cache
        label = "{}_{}".format(folder_name, name)
        transform_name = label + "_#"
        transform = cmds.createNode("transform", name=transform_name)
        cache = cmds.createNode(
            "gpuCache",
            parent=transform,
            name="{}Shape".format(transform.rsplit("|", 1)[-1]),
        )
        namespace = namespace or transform

        # Colorize root transform
        project_name = context["project"]["name"]
        settings = get_project_settings(project_name)
        color = get_load_color_for_product_base_type("model", settings)
        if color is not None:
            red, green, blue = color
            cmds.setAttr(transform + ".useOutlinerColor", 1)
            cmds.setAttr(
                transform + ".outlinerColor", red, green, blue
            )

        # Set the cache filepath
        path = self.filepath_from_context(context)
        cmds.setAttr(cache + '.cacheFileName', path, type="string")
        cmds.setAttr(cache + '.cacheGeomPath', "|", type="string")    # root
        if cmds.attributeQuery("aiNamespace", node=cache, exists=True):
            # Set Arnold namespace attribute to ensure shaders are loaded uniquely
            # when a gpu cache is loaded multiple times
            cmds.setAttr(
                cache + ".aiNamespace", namespace, type="string"
            )

        imprint_container(
            cache,
            name=name,
            namespace=namespace,
            context=context,
            loader=self.__class__.__name__,
            prefix="AYON_")

        self[:] = [transform, cache]
        return cache

    def update(self, container, context):
        if self._is_legacy_container(container):
            return self._legacy_update(container, context)

        cache = container["objectName"]

        # Update the cache
        path = self.filepath_from_context(context)
        cmds.setAttr(cache + ".cacheFileName", path, type="string")

        # Update metadata
        for key, value in [
            ("AYON_representation", context["representation"]["id"]),
            ("AYON_project_name", context["project"]["name"]),
        ]:
            set_attribute(key, value, cache)

    def switch(self, container, context):
        self.update(container, context)

    def remove(self, container):
        if self._is_legacy_container(container):
            return self._legacy_remove(container)

        # Remove shape and empty parent transforms
        # If the shape was instanced, remove each empty parent transform
        cache = container["objectName"]
        paths = cmds.ls(cache, allPaths=True, long=True) or []
        transforms = cmds.listRelatives(paths, parent=True, fullPath=True) or []

        if paths:
            cmds.delete(paths)

        empty_transforms = [
            transform
            for transform in set(transforms)
            if cmds.objExists(transform)
            and not cmds.listRelatives(transform, children=True)
        ]
        if empty_transforms:
            cmds.delete(empty_transforms)

    def _is_legacy_container(self, container):
        """The GPU caches used to be containerized in Maya as objectSets
        like most other Maya loaders - however, this has the overhead of adding
        redundant bloat to the Maya scene and disallowed the loaded gpuCaches
        to be regularly duplicated.

        As such, any container that is an objectSet is considered legacy
        """
        return cmds.nodeType(container["objectName"]) == "objectSet"

    def _legacy_update(self, container, context):
        path = self.filepath_from_context(context)

        # Update the cache
        members = cmds.sets(container['objectName'], query=True)
        caches = cmds.ls(members, type="gpuCache", long=True)

        assert len(caches) == 1, "This is a bug"
        for cache in caches:
            cmds.setAttr(cache + ".cacheFileName", path, type="string")

        for key, value in [
            ("representation", context["representation"]["id"]),
            ("project_name", context["project"]["name"]),
        ]:
            set_attribute(key, value, container["objectName"])

    def _legacy_remove(self, container):
        members = cmds.sets(container['objectName'], query=True)
        cmds.lockNode(members, lock=False)
        cmds.delete([container['objectName']] + members)

        # Clean up the namespace
        try:
            cmds.namespace(removeNamespace=container['namespace'],
                           deleteNamespaceContent=True)
        except RuntimeError:
            pass