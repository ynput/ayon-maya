"""Host API required Work Files tool"""
import os
import contextlib
from maya import cmds, mel

# Additional `cmds.file` flags used by `open_file`, see `open_file_options`
_open_file_options = {}


def file_extensions():
    return [".ma", ".mb"]


def has_unsaved_changes():
    return cmds.file(query=True, modified=True)


def save_file(filepath):
    cmds.file(rename=filepath)
    ext = os.path.splitext(filepath)[1]
    if ext == ".mb":
        file_type = "mayaBinary"
    else:
        file_type = "mayaAscii"
    cmds.file(save=True, type=file_type)


@contextlib.contextmanager
def open_file_options(**options):
    """Open files with additional `cmds.file` flags within this context.

    Example:
        >>> with open_file_options(loadReferenceDepth="none"):
        ...     open_file(filepath)

    Args:
        **options: Flags passed to `cmds.file` by `open_file`.

    """
    global _open_file_options
    previous_options = _open_file_options
    _open_file_options = {**previous_options, **options}
    try:
        yield
    finally:
        _open_file_options = previous_options


def open_file(filepath, interactive=False):
    """Open a Maya scene.

    By default the scene opens the same way for every user: Maya's
    File > Open options do not apply and no dialog is shown.

    Args:
        filepath (str): Path to the scene.
        interactive (bool): Open the scene like Maya's File > Open does,
            for opens a user started from the UI. The user's File > Open
            options apply and, with "Selective preload" on, the Preload
            Reference Editor asks which references to load. Ignored in
            batch mode.

    Returns:
        Optional[str]: The opened scene, or None when the user cancelled
            the Preload Reference Editor.

    """
    options = _open_file_options
    if interactive and not cmds.about(batch=True):
        options = {**_get_file_open_preferences(), **options}
        if cmds.optionVar(query="fileSelPreload"):
            return _open_file_with_preload(filepath, options)
    return cmds.file(filepath, open=True, force=True, **options)


def _get_file_open_preferences():
    """Return `cmds.file` flags for the user's File > Open options.

    These are the flags Maya's File > Open adds in `performFileAction.mel`.

    Returns:
        dict[str, Any]: Flags for `cmds.file`.

    """
    flags = {}
    if (
        cmds.optionVar(exists="fileExecuteSN")
        and not cmds.optionVar(query="fileExecuteSN")
    ):
        flags["executeScriptNodes"] = False
    if cmds.optionVar(query="fileIgnoreVersion"):
        flags["ignoreVersion"] = True
    load_setting = cmds.optionVar(query="fileOpenRefLoadSetting")
    if load_setting and load_setting != "default":
        flags["loadReferenceDepth"] = load_setting
    if cmds.optionVar(query="fileOpenReserveNamespaces"):
        flags["reserveNamespaces"] = True
    return flags


def _open_file_with_preload(filepath, options):
    """Open a scene with the references picked in the Preload Reference Editor.

    Like File > Open with "Selective preload" on, the editor starts from the
    reference load setting and the scene is then opened with only the picked
    load settings.

    Args:
        filepath (str): Path to the scene.
        options (dict[str, Any]): Flags for `cmds.file`.

    Returns:
        Optional[str]: The opened scene, or None when the user cancelled.

    """
    build_options = {}
    if "loadReferenceDepth" in options:
        build_options["loadReferenceDepth"] = options["loadReferenceDepth"]
    cmds.file(
        filepath,
        open=True,
        force=True,
        buildLoadSettings=True,
        **build_options
    )

    # The first load setting is the scene itself
    if cmds.selLoadSettings(query=True, numSettings=True) < 2:
        return cmds.file(filepath, open=True, force=True, **options)

    if not _show_preload_reference_editor(filepath):
        return None
    return cmds.file(
        filepath,
        open=True,
        force=True,
        loadSettings="implicitLoadSettings"
    )


def _show_preload_reference_editor(filepath):
    """Let the user pick the references to load in a modal dialog.

    Maya's own Preload Reference Editor opens the scene deferred from its
    Open button. Its panel is hosted in a dialog here that only returns the
    choice, so the scene is opened right after, before `open_file` returns.

    Args:
        filepath (str): Path to the scene the load settings are built for.

    Returns:
        bool: Whether the user clicked Open.

    """
    dialog_name = "preloadReferenceEditorDialog"
    panel = dialog_name + "preloadReferenceEditorPanel"

    def build_ui():
        form = cmds.setParent(query=True)
        mel.eval('createPreloadRefEdPanel "{}"'.format(dialog_name))
        if cmds.about(mac=True):
            # On macOS Maya builds the panel in a form layout of its own
            child = cmds.formLayout(form, query=True, childArray=True)[0]
            cmds.formLayout(form, edit=True, attachForm=[
                (child, side, 0)
                for side in ("top", "left", "right", "bottom")
            ])
        for button, result in (
            ("preloadOpenButton", "Open"),
            ("preloadCancelButton", "Cancel"),
        ):
            cmds.button(
                button,
                edit=True,
                command=lambda _, r=result: cmds.layoutDialog(dismiss=r)
            )

    mel.eval('source "preloadReferenceEditorPanel.mel"')
    cmds.optionVar(stringValue=("preloadRefEdTopLevelFile", filepath))
    try:
        result = cmds.layoutDialog(
            title="Preload Reference Editor", ui=build_ui
        )
    finally:
        cmds.optionVar(stringValue=("preloadRefEdTopLevelFile", ""))
        # Opening the scene deletes the load settings the panel shows
        if cmds.preloadRefEd(panel, exists=True):
            cmds.preloadRefEd(panel, edit=True, unParent=True)
            cmds.deleteUI(panel)
    return result == "Open"


def new_file():
    return cmds.file(new=True, force=True)


def current_file():

    current_filepath = cmds.file(query=True, sceneName=True)
    if not current_filepath:
        return None

    return current_filepath
