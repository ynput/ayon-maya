import json

from pydantic import validator
from ayon_server.exceptions import BadRequestException
from ayon_server.settings import BaseSettingsModel, SettingsField


class ScriptsmenuSubmodel(BaseSettingsModel):
    """Item Definition"""
    _isGroup = True
    type: str = SettingsField(title="Type")
    command: str = SettingsField(title="Command", widget="textarea")
    sourcetype: str = SettingsField(title="Source Type")
    title: str = SettingsField(title="Title")
    tooltip: str = SettingsField(title="Tooltip")
    tags: list[str] = SettingsField(
        default_factory=list, title="A list of tags"
    )


_definition_mode_type = [
    {"value": "definition", "label": "Menu Builder"},
    {"value": "definition_json", "label": "Raw JSON (advanced)"}
]


class ScriptsmenuModel(BaseSettingsModel):
    """Add a custom scripts menu to Maya"""
    _isGroup = True

    name: str = SettingsField("", title="Menu Name")

    definition_type: str = SettingsField(
        title="Define menu using",
        description="Choose the way to define the custom scripts menu "
                    "via settings",
        enum_resolver=lambda: _definition_mode_type,
        conditional_enum=True,
        default="definition"
    )
    definition: list[ScriptsmenuSubmodel] = SettingsField(
        default_factory=list,
        title="Menu Definition",
        description="Scriptmenu Items Definition"
    )
    definition_json: str = SettingsField(
        "[]", title="Menu Definition JSON", widget="textarea",
        description=(
            "Define the custom tools menu using a JSON list. "
            "For more details on the JSON format, see "
            "[here](https://github.com/Colorbleed/scriptsmenu?tab=readme-ov-file#configuration)."  # noqa: E501
        )
    )

    @validator("definition_json")
    def validate_json(cls, value):
        if not value.strip():
            return "[]"
        try:
            converted_value = json.loads(value)
            success = isinstance(converted_value, list)
        except json.JSONDecodeError:
            success = False

        if not success:
            raise BadRequestException(
                "The definition can't be parsed as json list object"
            )
        return value


DEFAULT_SCRIPTSMENU_SETTINGS = {
    "name": "Custom Tools",
    "definition_type": "definition",
    "definition": [
        {
            "type": "action",
            "command": (
                "import os; from qtpy import QtCore, QtGui; "
                "QtGui.QDesktopServices.openUrl("
                "QtCore.QUrl.fromLocalFile(os.environ['AYON_WORKDIR']))"
            ),
            "sourcetype": "python",
            "title": "Open Work Directory",
            "tooltip": "Open the work directory of the current task.",
            "tags": ["pipeline"]
        },
        {
            "type": "separator",
            "command": "",
            "sourcetype": "",
            "title": "",
            "tooltip": "",
            "tags": []
        },
        {
            "type": "action",
            "command": (
                "import ayon_api; from maya import cmds; "
                "from ayon_core.pipeline import get_current_project_name, "
                "get_current_folder_path; "
                "folder = ayon_api.get_folder_by_path("
                "get_current_project_name(), get_current_folder_path()); "
                "cmds.confirmDialog(title=folder['path'], message=chr(10).join("
                "f'{key}: {value}' for key, value in "
                "sorted(folder['attrib'].items()) if value is not None))"
            ),
            "sourcetype": "python",
            "title": "Show Folder Attributes",
            "tooltip": "Show the AYON attributes of the current folder, "
                       "like frame range, fps and resolution.",
            "tags": ["pipeline"]
        }
    ],
    "definition_json": "[]"
}
