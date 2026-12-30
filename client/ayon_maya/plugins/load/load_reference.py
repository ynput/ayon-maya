from __future__ import annotations

import contextlib
import difflib
from typing import Any

from ayon_core.lib import BoolDef, TextDef
from ayon_core.pipeline.load import ContainerItem, RepresentationContext
from ayon_maya.api import plugin
from ayon_maya.api.lib import (
    RigSetsNotExistError,
    CameraInstanceCreationError,
    create_rig_animation_instance,
    create_camera_instance,
    get_container_members,
    get_creator_identifier,
    maintained_selection,
    parent_nodes,
    get_reference_node,
    get_custom_namespace,
    set_attribute,
    unlocked,
    update_animation_instance,
)
from maya import cmds


@contextlib.contextmanager
def preserve_time_units():
    """Preserve current frame, frame range and fps"""
    frame = cmds.currentTime(query=True)
    fps = cmds.currentUnit(query=True, time=True)
    start = cmds.playbackOptions(query=True, minTime=True)
    end = cmds.playbackOptions(query=True, maxTime=True)
    anim_start = cmds.playbackOptions(query=True, animationStartTime=True)
    anim_end = cmds.playbackOptions(query=True, animationEndTime=True)
    try:
        yield
    finally:
        cmds.currentUnit(time=fps, updateAnimation=False)
        cmds.currentTime(frame)
        cmds.playbackOptions(minTime=start,
                             maxTime=end,
                             animationStartTime=anim_start,
                             animationEndTime=anim_end)


@contextlib.contextmanager
def preserve_modelpanel_cameras(container, log=None):
    """Preserve camera members of container in the modelPanels.

    This is used to ensure a camera remains in the modelPanels after updating
    to a new version.

    """

    # Get the modelPanels that used the old camera
    members = get_container_members(container)
    old_cameras = set(cmds.ls(members, type="camera", long=True))
    if not old_cameras:
        # No need to manage anything
        yield
        return

    panel_cameras = {}
    for panel in cmds.getPanel(type="modelPanel") or []:
        cam = cmds.ls(cmds.modelPanel(panel, query=True, camera=True),
                      long=True)[0]

        # Often but not always maya returns the transform from the
        # modelPanel as opposed to the camera shape, so we convert it
        # to explicitly be the camera shape
        if cmds.nodeType(cam) != "camera":
            cam = cmds.listRelatives(cam,
                                     children=True,
                                     fullPath=True,
                                     type="camera")[0]
        if cam in old_cameras:
            panel_cameras[panel] = cam

    if not panel_cameras:
        # No need to manage anything
        yield
        return

    try:
        yield
    finally:
        new_members = get_container_members(container)
        new_cameras = set(cmds.ls(new_members, type="camera", long=True))
        if new_cameras:
            for panel, cam_name in panel_cameras.items():

                new_camera = None
                if cam_name in new_cameras:
                    new_camera = cam_name
                elif len(new_cameras) == 1:
                    new_camera = next(iter(new_cameras))
                else:
                    # Multiple cameras in the updated container but not an
                    # exact match detected by name. Find the closest match
                    matches = difflib.get_close_matches(
                        word=cam_name,
                        possibilities=new_cameras,
                        n=1
                    )
                    if matches:
                        new_camera = matches[0]  # best match
                        if log:
                            log.info(
                                f"Camera in '{panel}' restored with closest "
                                f"match camera: {new_camera} "
                                f"(before: {cam_name})"
                            )

                if not new_camera:
                    # Unable to find the camera to re-apply in the modelpanel
                    continue

                cmds.modelPanel(panel, edit=True, camera=new_camera)


class ReferenceLoader(plugin.ReferenceLoadPlugin):
    """Reference file"""

    product_base_types = {
        "model",
        "pointcache",
        "proxyAbc",
        "animation",
        "mayaAscii",
        "mayaScene",
        "setdress",
        "layout",
        "camera",
        "rig",
        "camerarig",
        "staticMesh",
        "skeletalMesh",
        "mvLook",
        "matchmove",
    }

    representations = {"*"}
    extensions = {"ma", "abc", "fbx", "mb"}

    label = "Reference"
    order = -10
    icon = {"type": "awesome-font", "name": "code-fork", "color": "orange"}

    def load(self, items):
        cmds.loadPlugin("AbcImport.mll", quiet=True)
        return super().load(items)

    def process_reference(
        self,
        context: RepresentationContext,
        namespace: str,
        options: dict[str, Any],
    ) -> list[str]:
        product_base_type = context.product_base_type

        # True by default to keep legacy behaviours
        attach_to_root = options.get("attach_to_root", True)
        group_name = options["group_name"]

        # no group shall be created
        if not attach_to_root:
            group_name = namespace

        kwargs = {}
        if "file_options" in options:
            kwargs["options"] = options["file_options"]
        if "file_type" in options:
            kwargs["type"] = options["file_type"]

        path = self.filepath_from_context(context)
        reference_settings = self.load_settings["reference_loader"]
        with maintained_selection():
            file_url = self.prepare_root_value(path, context.project_name)
            nodes = cmds.file(file_url,
                              namespace=namespace,
                              sharedReferenceFile=False,
                              reference=True,
                              returnNewNodes=True,
                              groupReference=attach_to_root,
                              groupName=group_name,
                              **kwargs)

            shapes = cmds.ls(nodes, shapes=True, long=True)

            new_nodes = (list(set(nodes) - set(shapes)))

            # if there are cameras, try to lock their transforms
            self._lock_camera_transforms(new_nodes)

            current_namespace = cmds.namespaceInfo(currentNamespace=True)

            if current_namespace != ":":
                group_name = current_namespace + ":" + group_name

            if attach_to_root:
                group_name = "|" + group_name
                roots = cmds.listRelatives(group_name,
                                           children=True,
                                           fullPath=True) or []

                if product_base_type not in {
                    "layout", "setdress", "mayaAscii", "mayaScene"
                }:
                    # QUESTION Why do we need to exclude these families?
                    with parent_nodes(roots, parent=None):
                        cmds.xform(group_name, zeroTransformPivots=True)

                color = plugin.get_load_color_for_product_base_type(
                    product_base_type, self.project_settings
                )
                if color is not None:
                    red, green, blue = color
                    cmds.setAttr("{}.useOutlinerColor".format(group_name), 1)
                    cmds.setAttr(
                        "{}.outlinerColor".format(group_name),
                        red,
                        green,
                        blue
                    )

                if reference_settings.get("display_handle", True):
                    self._set_display_handle(group_name)

            if product_base_type == "rig":
                options["lock_instance"] = (
                    reference_settings["lock_animation_instance_on_load"]
                )
                self._post_process_rig(new_nodes, namespace, context, options)
            else:
                if "translate" in options:
                    if not attach_to_root and new_nodes:
                        root_nodes = cmds.ls(new_nodes, assemblies=True,
                                             long=True)
                        # we assume only a single root is ever loaded
                        group_name = root_nodes[0]
                    cmds.setAttr("{}.translate".format(group_name),
                                 *options["translate"])

            if (
                product_base_type == "camerarig"
                and reference_settings.get(
                    "create_camera_instance_on_load", False
                )
            ):
                self._post_process_camera(
                    new_nodes, namespace, context, options
                )

            return new_nodes

    def update(self, items):
        # Containers updated to another product get a new namespace
        reference_settings = self.load_settings["reference_loader"]
        renamed_ids = set()
        if reference_settings.get("update_namespace_on_switch", False):
            current_contexts = self.get_current_contexts(
                [container for container, _ in items]
            )
            for container, context in items:
                current_context = current_contexts[container.id]
                if (
                    current_context is not None
                    and current_context.product_entity["id"]
                    != context.product_entity["id"]
                ):
                    renamed_ids.add(container.id)
        self.load_context.operation_shared_data[
            "maya_reference_renamed_ids"
        ] = renamed_ids
        return super().update(items)

    def _update_container(
        self, container: ContainerItem, context: RepresentationContext
    ) -> None:
        node = container.scene_identifier
        with preserve_modelpanel_cameras(node, log=self.log):
            super()._update_container(container, context)

        # We also want to lock camera transforms on any new cameras in the
        # reference or for a camera which might have changed names.
        members = get_container_members(node)
        self._lock_camera_transforms(members)

        renamed_ids = self.load_context.operation_shared_data[
            "maya_reference_renamed_ids"
        ]
        if container.id in renamed_ids:
            self._update_namespace(
                node, context, self.load_settings["reference_loader"]
            )

    def remove(self, containers):
        # Rigs need their animation instances removed too
        self.load_context.operation_shared_data[
            "maya_reference_product_base_types"
        ] = {
            container_id: context.product_base_type if context else None
            for container_id, context in self.get_current_contexts(
                containers
            ).items()
        }
        return super().remove(containers)

    def _remove_container(self, container: ContainerItem) -> None:
        product_base_types = self.load_context.operation_shared_data[
            "maya_reference_product_base_types"
        ]
        if product_base_types.get(container.id) == "rig":
            # Special handling needed for rig containers
            self._remove_rig(container)
            return

        super()._remove_container(container)

    def _remove_rig(self, container: ContainerItem):
        """Remove linked animation instance no matter if it
        is locked or not.

        Args:
            container (ContainerItem): The container to remove.
        """
        members = get_container_members(container.scene_identifier)
        object_sets = set()
        for member in members:
            object_sets.update(
                cmds.listSets(object=member, extendToShape=False) or []
            )

        super()._remove_container(container)
        # After the deletion, we check which object sets are still existing
        # because maya may auto-delete empty object sets if they are not locked
        # This way we can clean up remaining animation instances that were
        # locked
        object_sets = cmds.ls(object_sets, type="objectSet")
        for object_set in object_sets:
            # Only consider locked object sets
            locked = cmds.lockNode(object_set, query=True)
            if not locked:
                continue

            # Ignore referenced object sets
            if cmds.referenceQuery(object_set, isNodeReferenced=True):
                continue

            # Then only here confirm whether this is an animation instance, if so
            # then we will want to auto-remove the instance
            if get_creator_identifier(object_set) == "io.openpype.creators.maya.animation":
                cmds.lockNode(object_set, lock=False)
                cmds.delete(object_set)

    def _post_process_rig(self, nodes, namespace, context, options):
        try:
            create_rig_animation_instance(
                nodes,
                context.to_legacy_dict(),
                namespace,
                options=options,
                log=self.log,
                create_context=self.get_create_context(),
            )
        except RigSetsNotExistError as exc:
            self.log.warning(
                "Missing rig sets for animation instance creation: %s", exc)

    def _post_process_camera(self, nodes, namespace, context, options):
        try:
            create_camera_instance(
                nodes,
                context.to_legacy_dict(),
                namespace,
                options=options,
                log=self.log,
                create_context=self.get_create_context(),
            )
        except CameraInstanceCreationError as exc:
            self.log.warning(
                "Failed to create camera instance: %s", exc
            )

    def _lock_camera_transforms(self, nodes):
        cameras = cmds.ls(nodes, type="camera")
        if not cameras:
            return

        # Check the Maya version, lockTransform has been introduced since
        # Maya 2016.5 Ext 2
        version = int(cmds.about(version=True))
        if version >= 2016:
            for camera in cameras:
                cmds.camera(camera, edit=True, lockTransform=True)
        else:
            self.log.warning("This version of Maya does not support locking of"
                             " transforms of cameras.")

    def _set_display_handle(self, group_name: str):
        """Enable display handle and move select handle to object center"""
        cmds.setAttr(f"{group_name}.displayHandle", True)
        # get bounding box
        # Bugfix: We force a refresh here because there is a reproducable case
        # with Advanced Skeleton rig where the call to `exactWorldBoundingBox`
        # directly after the reference without it breaks the behavior of the
        # rigs making it appear as if parts of the mesh are static.
        # TODO: Preferably we have a better fix than requiring refresh on loads
        cmds.refresh()
        bbox = cmds.exactWorldBoundingBox(group_name)
        # get pivot position on world space
        pivot = cmds.xform(group_name, q=True, sp=True, ws=True)
        # center of bounding box
        cx = (bbox[0] + bbox[3]) / 2
        cy = (bbox[1] + bbox[4]) / 2
        cz = (bbox[2] + bbox[5]) / 2
        # add pivot position to calculate offset
        cx += pivot[0]
        cy += pivot[1]
        cz += pivot[2]
        # set selection handle offset to center of bounding box
        cmds.setAttr(f"{group_name}.selectHandleX", cx)
        cmds.setAttr(f"{group_name}.selectHandleY", cy)
        cmds.setAttr(f"{group_name}.selectHandleZ", cz)

    def _update_namespace(
            self,
            container_node: str,
            context: RepresentationContext,
            reference_loader_settings: dict,
        ) -> None:
        """Update the namespace of the reference node.

        Args:
            container_node (str): The container objectSet.
            context (RepresentationContext): Representation updated to.
            reference_loader_settings (dict): The reference loader settings dictionary.
        """
        # Update namespace on reference node
        members = get_container_members(container_node)
        reference_node = get_reference_node(members, self.log)
        namespace_template = reference_loader_settings.get("namespace")
        if not namespace_template:
            self.log.warning(
                "No namespace template found in reference_loader settings; "
                "skipping namespace update."
            )
            return
        custom_namespace = namespace_template.format_map(
            self.get_namespace_template_data(context)
        )
        new_namespace = get_custom_namespace(custom_namespace)
        old_namespace = cmds.referenceQuery(
            reference_node,
            namespace=True
        ).strip(":")
        if context.product_base_type == "rig":
            update_animation_instance(
                container_node,
                context.to_legacy_dict(),
                new_namespace,
                create_context=self.get_create_context(),
            )
        set_attribute(
            node=container_node,
            attribute="namespace",
            value=new_namespace
        )

        cmds.namespace(rename=(old_namespace, new_namespace))

        with unlocked(reference_node):
            cmds.rename(reference_node, f"{new_namespace}RN")


class MayaUSDReferenceLoader(ReferenceLoader):
    """Reference USD file to native Maya nodes using MayaUSDImport reference"""

    label = "Reference Maya USD"
    product_base_types = {"usd"}
    representations = {"*"}
    extensions = {"usd", "usda", "usdc"}

    options = ReferenceLoader.options + [
        BoolDef(
            "readAnimData",
            label="Load anim data",
            default=True,
            tooltip="Load animation data from USD file"
        ),
        BoolDef(
            "useAsAnimationCache",
            label="Use as animation cache",
            default=True,
            tooltip=(
                "Imports geometry prims with time-sampled point data using a "
                "point-based deformer that references the imported "
                "USD file.\n"
                "This provides better import and playback performance when "
                "importing time-sampled geometry from USD, and should "
                "reduce the weight of the resulting Maya scene."
            )
        ),
        BoolDef(
            "importInstances",
            label="Import instances",
            default=True,
            tooltip=(
                "Import USD instanced geometries as Maya instanced shapes. "
                "Will flatten the scene otherwise."
            )
        ),
        TextDef(
            "primPath",
            label="Prim Path",
            default="/",
            tooltip=(
                "Name of the USD scope where traversing will begin.\n"
                "The prim at the specified primPath (including the prim) will "
                "be imported.\n"
                "Specifying the pseudo-root (/) means you want "
                "to import everything in the file.\n"
                "If the passed prim path is empty, it will first try to "
                "import the defaultPrim for the rootLayer if it exists.\n"
                "Otherwise, it will behave as if the pseudo-root was passed "
                "in."
            )
        )
    ]

    file_type = "USD Import"

    def load(self, items):
        cmds.loadPlugin("mayaUsdPlugin", quiet=True)
        return super().load(items)

    def process_reference(self, context, namespace, options):
        def bool_option(key, default):
            # Shorthand for getting optional boolean file option from options
            value = int(bool(options.get(key, default)))
            return "{}={}".format(key, value)

        def string_option(key, default):
            # Shorthand for getting optional string file option from options
            value = str(options.get(key, default))
            return "{}={}".format(key, value)

        options["file_options"] = ";".join([
            string_option("primPath", default="/"),
            bool_option("importInstances", default=True),
            bool_option("useAsAnimationCache", default=True),
            bool_option("readAnimData", default=True),
            # TODO: Expose more parameters
            # "preferredMaterial=none",
            # "importRelativeTextures=Automatic",
            # "useCustomFrameRange=0",
            # "startTime=0",
            # "endTime=0",
            # "importUSDZTextures=0"
            # Avoid any automatic up-axis and unit conversions
            # TODO: Expose as optional options
            "upAxis=0",
            "unit=0"
        ])
        options["file_type"] = self.file_type

        # Maya USD import reference has the tendency to change the time slider
        # range and current frame, so we force revert it after
        with preserve_time_units():
            return super().process_reference(context, namespace, options)

    def _update_container(self, container, context):
        # Maya USD import reference has the tendency to change the time slider
        # range and current frame, so we force revert it after
        with preserve_time_units():
            super()._update_container(container, context)
