import os
import logging
from collections import defaultdict

import ayon_api
import maya.cmds as cmds

from ayon_core.pipeline import (
    registered_host,
    get_current_project_name,
)
from ayon_core.pipeline.load import LoadContext
from ayon_maya.api import lib

from .vray_proxies import get_alembic_ids_cache
from . import arnold_standin

log = logging.getLogger(__name__)


def get_workfile():
    path = cmds.file(query=True, sceneName=True) or "untitled"
    return os.path.basename(path)


def get_workfolder():
    return os.path.dirname(cmds.file(query=True, sceneName=True))


def select(nodes):
    cmds.select(nodes)


def get_namespace_from_node(node):
    """Get the namespace from the given node

    Args:
        node (str): name of the node

    Returns:
        namespace (str)

    """
    parts = node.rsplit("|", 1)[-1].rsplit(":", 1)
    return parts[0] if len(parts) > 1 else u":"


def get_selected_nodes():
    """Get information from current selection"""

    selection = cmds.ls(selection=True, long=True)
    hierarchy = lib.get_all_children(selection,
                                     ignore_intermediate_objects=True)
    return list(hierarchy.union(selection))


def get_all_asset_nodes():
    """Get all assets from the scene, container based

    Returns:
        list: list of dictionaries
    """
    return cmds.ls(dag=True, noIntermediate=True, long=True)


def create_folder_id_hash(nodes):
    """Create a hash based on cbId attribute value
    Args:
        nodes (list): a list of nodes

    Returns:
        dict
    """
    node_id_hash = defaultdict(list)
    for node in nodes:
        # iterate over content of reference node
        if cmds.nodeType(node) == "reference":
            ref_hashes = create_folder_id_hash(
                list(set(cmds.referenceQuery(node, nodes=True, dp=True))))
            for folder_id, ref_nodes in ref_hashes.items():
                node_id_hash[folder_id] += ref_nodes
        elif cmds.pluginInfo('vrayformaya', query=True,
                             loaded=True) and cmds.nodeType(
                node) == "VRayProxy":
            path = cmds.getAttr("{}.fileName".format(node))
            ids = get_alembic_ids_cache(path)
            for k, _ in ids.items():
                id = k.split(":")[0]
                node_id_hash[id].append(node)
        elif cmds.nodeType(node) in {"aiStandIn", "gpuCache"}:
            for id, _ in arnold_standin.get_nodes_by_id(node).items():
                id = id.split(":")[0]
                node_id_hash[id].append(node)
        else:
            value = lib.get_id(node)
            if value is None:
                continue

            folder_id = value.split(":")[0]
            node_id_hash[folder_id].append(node)

    return dict(node_id_hash)


def get_scene_project_names():
    """Return names of projects that containers in the scene are loaded from.

    Returns:
        set[str]: Project names.

    """
    current_project_name = get_current_project_name()
    return {
        container.get("project_name") or current_project_name
        for container in registered_host().ls()
    }


def create_items_from_nodes(nodes, project_name):
    """Create an item for the view based the container and content of it

    It fetches the look document based on the folder id found in the content.
    The item will contain all important information for the tool to work.

    If there is an folder id which is not registered in the project's collection
    it will log a warning message.

    Args:
        nodes (list): list of maya nodes
        project_name (str): Project to find the folders and looks in.

    Returns:
        list of dicts

    """

    folder_view_items = []

    id_hashes = create_folder_id_hash(nodes)

    if not id_hashes:
        log.warning("No id hashes")
        return folder_view_items

    folder_ids = set(id_hashes.keys())

    # Ignore invalid ids
    folder_ids = {
        folder_id for folder_id in folder_ids
        if ayon_api.utils.convert_entity_id(folder_id)
    }

    folder_entities = ayon_api.get_folders(
        project_name, folder_ids, fields={"id", "path"}
    )
    folder_entities_by_id = {
        folder_entity["id"]: folder_entity
        for folder_entity in folder_entities
    }

    looks_by_folder_id = defaultdict(list)
    for product_entity in lib.list_looks(project_name, folder_entities_by_id):
        looks_by_folder_id[product_entity["folderId"]].append(product_entity)

    for folder_id, id_nodes in id_hashes.items():
        folder_entity = folder_entities_by_id.get(folder_id)
        # Skip if folder id is not found
        if not folder_entity:
            log.warning(
                "Id found on {num} nodes for which no folder is found in"
                " project '{project_name}', skipping '{folder_id}'".format(
                    num=len(id_nodes),
                    project_name=project_name,
                    folder_id=folder_id
                )
            )
            continue

        looks = looks_by_folder_id[folder_entity["id"]]

        # Collect namespaces the folder is found in
        namespaces = set()
        for node in id_nodes:
            namespace = get_namespace_from_node(node)
            namespaces.add(namespace)

        folder_view_items.append({
            "label": folder_entity["path"],
            "project_name": project_name,
            "folder_entity": folder_entity,
            "looks": looks,
            "namespaces": namespaces
        })

    return folder_view_items


def remove_unused_looks():
    """Removes all loaded looks for which none of the shaders are used.

    This will cleanup all loaded "LookLoader" containers that are unused in
    the current scene.

    """

    load_context = LoadContext(registered_host())

    unused = []
    for container in load_context.get_containers().values():
        if container.load_plugin_identifier != "LookLoader":
            continue
        members = lib.get_container_members(container.scene_identifier)
        look_sets = cmds.ls(members, type="objectSet")
        for look_set in look_sets:
            # If the set is used than we consider this look *in use*
            if cmds.sets(look_set, query=True):
                break
        else:
            log.info(
                "Removing unused look container: %s",
                container.scene_identifier
            )
            unused.append(container)

    result = load_context.remove_containers(unused)
    for item_result in result.errors:
        log.warning(
            "Failed to remove %s: %s",
            item_result.item.scene_identifier, item_result.error
        )

    log.info("Finished removing unused looks. (see log for details)")
