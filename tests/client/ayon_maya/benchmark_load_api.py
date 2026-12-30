"""Benchmark the load API against the legacy loaders in Maya.

Loads, lists, updates and removes gpuCache containers with:
- legacy: 'GpuCacheLoader' of a git ref (default 'origin/develop'), called
    the way the loader tool and scene inventory of ayon-core develop do.
- new: the 'GpuCacheLoader' load plugin of this checkout via 'LoadContext'.

Both load the same alembic file. Entities and paths are faked, the server
is only used for project settings, so server queries of updates are not part
of these numbers.

WARNING: Creates new scenes (forcefully), discarding the current scene.

Run with mayapy, with the ayon-core client of the load API branch and its
python dependencies:

    mayapy tests/client/ayon_maya/benchmark_load_api.py
        --ayon-core <ayon-core>/client
        --site-packages <ayon-core>/.venv/Lib/site-packages
        --project <project name> --count 100

Needs AYON_SERVER_URL, AYON_API_KEY and AYON_BUNDLE_NAME in the environment.
"""
import argparse
import os
import subprocess
import sys
import tempfile
import time
import uuid

import maya.standalone

maya.standalone.initialize()

from maya import cmds  # noqa: E402

REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..")
)
LEGACY_LOADER = "client/ayon_maya/plugins/load/load_gpucache.py"


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--ayon-core", required=True)
    parser.add_argument("--site-packages", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--legacy-ref", default="origin/develop")
    return parser.parse_args()


class Timings:
    def __init__(self):
        self.rows = []

    def measure(self, label, func, legacy=None):
        start = time.perf_counter()
        result = func()
        seconds = time.perf_counter() - start
        self.rows.append((label, legacy, seconds))
        print(f"{label}: {seconds:.3f}s", flush=True)
        return result


def export_alembic(directory):
    cmds.file(new=True, force=True)
    cmds.loadPlugin("AbcExport", quiet=True)
    cube = cmds.polyCube(name="cube")[0]
    path = os.path.join(directory, "cube.abc").replace("\\", "/")
    cmds.AbcExport(j=f"-frameRange 1 1 -root |{cube} -file {path}")
    cmds.file(new=True, force=True)
    return path


def write_legacy_loader(directory, ref):
    content = subprocess.check_output(
        ["git", "-C", REPO_ROOT, "show", f"{ref}:{LEGACY_LOADER}"]
    )
    with open(os.path.join(directory, "load_gpucache.py"), "wb") as stream:
        stream.write(content)


def make_context(project_name, index):
    from ayon_core.pipeline.load import RepresentationContext

    product_id = uuid.uuid4().hex
    return RepresentationContext(
        project_entity={"name": project_name},
        folder_entity={
            "id": uuid.uuid4().hex,
            "name": f"asset{index}",
            "path": f"/assets/asset{index}",
        },
        product_entity={
            "id": product_id,
            "name": "modelMain",
            "productType": "model",
            "productBaseType": "model",
        },
        version_entity={
            "id": uuid.uuid4().hex, "version": 1, "productId": product_id
        },
        representation_entity={
            "id": uuid.uuid4().hex,
            "name": "abc",
            "context": {"ext": "abc"},
        },
    )


def count_containers(host):
    return len(list(host.get_containers()))


def main():
    args = parse_args()
    sys.path.insert(0, args.ayon_core)
    sys.path.insert(
        0, os.path.join(args.ayon_core, "ayon_core", "vendor", "python")
    )
    sys.path.insert(0, os.path.join(REPO_ROOT, "client"))
    sys.path.insert(0, os.path.join(
        REPO_ROOT, "client", "ayon_maya", "vendor", "python"
    ))
    sys.path.append(args.site_packages)
    os.environ["AYON_PROJECT_NAME"] = args.project

    from ayon_core.pipeline import (
        deregister_loader_plugin_path,
        register_host,
        register_loader_plugin_path,
    )
    from ayon_core.pipeline.load import (
        LoadContext,
        LoadItem,
        discover_loader_plugins,
        load_with_repre_context,
        register_load_plugin_path,
        remove_container,
    )
    from ayon_core.pipeline.load.plugins import LegacyLoadPlugin
    from ayon_core.settings import get_project_settings
    from ayon_maya.api import MayaHost
    from ayon_maya.api.pipeline import LOAD_PATH

    tmpdir = tempfile.mkdtemp(prefix="ayon_load_bench_")
    legacy_dir = os.path.join(tmpdir, "legacy")
    os.makedirs(legacy_dir)
    write_legacy_loader(legacy_dir, args.legacy_ref)
    abc_path = export_alembic(tmpdir)
    cmds.undoInfo(state=True, infinity=True)
    # Warm up, so neither side pays for the first plugin load or settings
    #   request
    cmds.loadPlugin("gpuCache", quiet=True)
    get_project_settings(args.project)

    host = MayaHost()
    register_host(host)
    register_load_plugin_path(LOAD_PATH)

    count = args.count
    contexts = [make_context(args.project, i) for i in range(count)]
    update_contexts = [make_context(args.project, i) for i in range(count)]
    timings = Timings()

    # --- Legacy loader, as ayon-core develop calls it
    register_loader_plugin_path(legacy_dir)
    discover_loader_plugins()
    timings.measure("legacy discovery (once)", discover_loader_plugins)
    legacy_cls = next(
        plugin for plugin in discover_loader_plugins()
        if plugin.__name__ == "GpuCacheLoader"
    )
    legacy_cls.filepath_from_context = classmethod(lambda cls, ctx: abc_path)

    cmds.file(new=True, force=True)
    timings.measure(
        f"legacy load {count}",
        lambda: [
            load_with_repre_context(legacy_cls, context.to_legacy_dict())
            for context in contexts
        ],
    )
    assert count_containers(host) == count
    records = timings.measure(
        f"list {count} (host.get_containers)",
        lambda: list(host.get_containers()),
    )
    timings.measure(
        f"legacy update {count} (loader only)",
        lambda: [
            legacy_cls().update(record, context.to_legacy_dict())
            for record, context in zip(records, update_contexts)
        ],
    )
    timings.measure(
        f"legacy remove {count} (loader only)",
        lambda: [legacy_cls().remove(record) for record in records],
    )
    assert count_containers(host) == 0

    cmds.file(new=True, force=True)
    for context in contexts:
        load_with_repre_context(legacy_cls, context.to_legacy_dict())
    records = list(host.get_containers())
    timings.measure(
        f"legacy remove {count} (remove_container, as scene inventory)",
        lambda: [remove_container(record) for record in records],
    )
    assert count_containers(host) == 0
    assert not cmds.ls(type="gpuCache")
    deregister_loader_plugin_path(legacy_dir)

    # --- New load plugin through LoadContext
    cmds.file(new=True, force=True)
    LoadContext(host).get_plugins()
    load_context = LoadContext(host)
    timings.measure("new discovery (once)", load_context.get_plugins)
    plugin = load_context.get_plugin("GpuCacheLoader")
    assert not isinstance(plugin, LegacyLoadPlugin), plugin
    plugin.filepath_from_context = lambda context: abc_path
    plugin_count = len(load_context.get_plugins())

    result = timings.measure(
        f"new load {count}",
        lambda: load_context.load_representations(
            "GpuCacheLoader", [LoadItem(context) for context in contexts]
        ),
    )
    assert result.success, result.errors[0].traceback
    assert count_containers(host) == count

    cmds.undo()
    undone = count_containers(host)
    cmds.redo()
    assert count_containers(host) == count
    print(f"one undo after new load leaves {undone} containers")

    def collect():
        load_context.reset_containers()
        return list(load_context.get_containers().values())

    containers = timings.measure(
        f"new list {count} (LoadContext, shared host listing)", collect
    )
    assert len(containers) == count
    timings.measure(
        f"list {count} once per plugin ({plugin_count} plugins)",
        lambda: [list(host.get_containers()) for _ in range(plugin_count)],
    )
    containers = collect()
    by_id = {
        context.representation_id: context for context in contexts
    }
    update_by_id = {
        context.representation_id: update_context
        for context, update_context in zip(contexts, update_contexts)
    }
    items = [
        (container, update_by_id[container.representation_id])
        for container in containers
        if container.representation_id in by_id
    ]
    result = timings.measure(
        f"new update {count} (loader only)",
        lambda: load_context.change_representations(items),
    )
    assert result.success, result.errors[0].traceback
    containers = collect()
    result = timings.measure(
        f"new remove {count} (LoadContext)",
        lambda: load_context.remove_containers(containers),
    )
    assert result.success, result.errors[0].traceback
    assert count_containers(host) == 0
    assert not cmds.ls(type="gpuCache")

    print()
    print(f"Maya {cmds.about(version=True)}, {count} gpuCache containers")
    for label, _, seconds in timings.rows:
        print(f"  {seconds:8.3f}s  {label}")


if __name__ == "__main__":
    main()
    maya.standalone.uninitialize()
