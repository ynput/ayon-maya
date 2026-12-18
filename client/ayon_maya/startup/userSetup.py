import os

from ayon_core.settings import get_project_settings
from ayon_core.pipeline import install_host, get_current_project_name
from ayon_maya.api import MayaHost, open_file

from maya import cmds


host = MayaHost()
install_host(host)

print("Starting AYON usersetup...")

project_name = get_current_project_name()
settings = get_project_settings(project_name)

# Loading plugins explicitly.
explicit_plugins_loading = settings["maya"]["explicit_plugins_loading"]
if explicit_plugins_loading["enabled"]:
    def _explicit_load_plugins():
        for plugin in explicit_plugins_loading["plugins_to_load"]:
            if plugin["enabled"]:
                print("Loading plug-in: " + plugin["name"])
                try:
                    cmds.loadPlugin(plugin["name"], quiet=True)
                except RuntimeError as e:
                    print(e)

    # We need to load plugins deferred as loading them directly does not work
    # correctly due to Maya's initialization.
    cmds.evalDeferred(
        _explicit_load_plugins,
        lowestPriority=True
    )

# Open Workfile Post Initialization.
# Mark host init has completed after that open, so we consider that initial
# file open to be part of the Maya startup process. It is marked in the same
# deferred call, because deferred callbacks run while the Preload Reference
# Editor is shown.
path = os.environ.pop("AYON_MAYA_WORKFILE_PATH", None)
if path:
    def _log_and_open():
        print("Opening \"{}\"".format(path))
        try:
            open_file(path, interactive=True)
        finally:
            host.on_init_end()
    cmds.evalDeferred(
        _log_and_open,
        lowestPriority=True
    )
else:
    cmds.evalDeferred(
        host.on_init_end,
        lowestPriority=True
    )

print("Finished AYON usersetup.")
