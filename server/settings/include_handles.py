from ayon_server.settings import (
    BaseSettingsModel,
    SettingsField,
    task_types_enum,
)


class IncludeByTaskTypeModel(BaseSettingsModel):
    task_type: list[str] = SettingsField(
        default_factory=list,
        title="Task types",
        enum_resolver=task_types_enum
    )
    include_handles: bool = SettingsField(
        True, title="Include handles in playback range"
    )
    include_handles_render: bool = SettingsField(
        True, title="Include handles in render range"
    )


class IncludeHandlesModel(BaseSettingsModel):
    """Maya dirmap settings."""
    # _layout = "expanded"
    include_handles_default: bool = SettingsField(
        True, title="Include handles in playback range by default"
    )
    include_handles_render_default: bool = SettingsField(
        True, title="Include handles in render range by default"
    )
    per_task_type: list[IncludeByTaskTypeModel] = SettingsField(
        default_factory=list,
        title="Include/exclude handles by task type"
    )


DEFAULT_INCLUDE_HANDLES = {
    "include_handles_default": False,
    "include_handles_render_default": False,
    "per_task_type": []
}
