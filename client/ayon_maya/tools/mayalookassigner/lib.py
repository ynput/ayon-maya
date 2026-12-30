from __future__ import annotations
import json
import logging
from typing import Optional

from ayon_api import get_representation_by_name

from ayon_core.pipeline import get_current_project_name
from ayon_maya.api import lib


log = logging.getLogger(__name__)


def get_look_relationships(
    version_id: str, project_name: Optional[str] = None
) -> dict:
    """Get relations for the look.

    Args:
        version_id (str): Parent version Id.
        project_name (Optional[str]): Project the version belongs to.
            Defaults to the current project.

    Returns:
        dict: Dictionary of relations.
    """

    if project_name is None:
        project_name = get_current_project_name()
    json_representation = get_representation_by_name(
        project_name, "json", version_id
    )

    # Load relationships
    shader_relation = lib.get_representation_path_by_project(
        project_name, json_representation
    )
    with open(shader_relation, "r") as f:
        relationships = json.load(f)

    return relationships


def load_look(
    version_id: str, project_name: Optional[str] = None
) -> tuple[list[str], str]:
    """Load look from version.

    Get look from version and invoke Loader for it.

    Args:
        version_id (str): Version ID
        project_name (Optional[str]): Project the version belongs to.
            Defaults to the current project.

    Returns:
        tuple[list[str], str]: List of loaded nodes and container node name.

    """

    if project_name is None:
        project_name = get_current_project_name()
    # Get representations of shader file and relationships
    look_representation = get_representation_by_name(
        project_name, "ma", version_id
    )

    container_node = lib.get_or_load_look_container(
        project_name, look_representation
    )
    return lib.get_container_members(container_node), container_node
