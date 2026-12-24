"""Benchmark the reference load plugin against the legacy loader in Maya.

Loads, updates and removes model and rig references with:
- legacy: 'ReferenceLoader' of a git ref (default 'origin/develop'), called
    the way the loader tool and scene inventory of ayon-core develop do.
- new: the 'ReferenceLoader' load plugin of this checkout via 'LoadContext'.

Entities are real, the first 'ma' representations of a model and a rig
product of the project, so removing queries the server like in production.
Files are generated: a model and a rig with the sets animation instances
need, so the numbers don't depend on the published files.

WARNING: Creates new scenes (forcefully), discarding the current scene.

Run with mayapy, with the ayon-core client of the load API branch and its
python dependencies:

    mayapy tests/client/ayon_maya/benchmark_reference_load_api.py
        --ayon-core <ayon-core>/client
        --site-packages <ayon-core>/.venv/Lib/site-packages
        --project <project name> --folder-path <folder with a task>
        --task <task name> --count 50 --rig-count 10

Needs AYON_SERVER_URL, AYON_API_KEY and AYON_BUNDLE_NAME in the environment.
"""
import argparse
import os
import subprocess
import sys
import tempfile
import time

import maya.standalone

maya.standalone.initialize()

from maya import cmds  # noqa: E402

REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..")
)
LEGACY_LOADER = "client/ayon_maya/plugins/load/load_reference.py"


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--ayon-core", required=True)
    parser.add_argument("--site-packages", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--folder-path", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--count", type=int, default=50)
    parser.add_argument("--rig-count", type=int, default=10)
    parser.add_argument("--legacy-ref", default="origin/develop")
    return parser.parse_args()


class Timings:
    def __init__(self):
        self.rows = []

    def measure(self, label, func):
        start = time.perf_counter()
        result = func()
        seconds = time.perf_counter() - start
        self.rows.append((label, seconds))
        print(f"{label}: {seconds:.3f}s", flush=True)
        return result


def export_files(directory):
    """Write a model and a rig file to reference."""
    paths = {}
    for name, sets in (("model", False), ("rig", True)):
        cmds.file(new=True, force=True)
        cube = cmds.polyCube(name="cube_GEO")[0]
        # Own shader, the default shading group is locked and not
        #   referenced, which develop fails on when removing rigs
        shader = cmds.shadingNode("lambert", asShader=True)
        shading_group = cmds.sets(
            renderable=True, noSurfaceShader=True, empty=True
        )
        cmds.connectAttr(
            f"{shader}.outColor", f"{shading_group}.surfaceShader"
        )
        cmds.sets(cube, forceElement=shading_group)
        group = cmds.group(cube, name=f"{name}_GRP")
        if sets:
            control = cmds.circle(name="ctrl_CTL")[0]
            cmds.parent(control, group)
            cmds.sets(cube, name="out_SET")
            cmds.sets(control, name="controls_SET")
        path = os.path.join(directory, f"{name}.ma").replace("\\", "/")
        cmds.file(rename=path)
        cmds.file(save=True, type="mayaAscii", force=True)
        paths[name] = path
    cmds.file(new=True, force=True)
    return paths


def write_legacy_loader(directory, ref):
    content = subprocess.check_output(
        ["git", "-C", REPO_ROOT, "show", f"{ref}:{LEGACY_LOADER}"]
    )
    with open(os.path.join(directory, "load_reference.py"), "wb") as stream:
        stream.write(content)


def get_context(load_context, project_name, product_base_type):
    import ayon_api

    product_ids = {
        product["id"]
        for product in ayon_api.get_products(
            project_name,
            product_base_types={product_base_type},
            fields={"id"},
        )
    }
    version_ids = {
        version["id"]
        for version in ayon_api.get_versions(
            project_name, product_ids=product_ids, fields={"id"}
        )
    }
    repre = next(
        ayon_api.get_representations(
            project_name,
            representation_names={"ma"},
            version_ids=version_ids,
            fields={"id"},
        ),
        None,
    )
    if repre is None:
        raise RuntimeError(
            f"No 'ma' representation of a {product_base_type}"
        )
    return load_context.get_representation_contexts(
        [repre["id"]], project_name
    )[repre["id"]]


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
    os.environ["AYON_FOLDER_PATH"] = args.folder_path
    os.environ["AYON_TASK_NAME"] = args.task

    import pyblish.api
    from ayon_core.pipeline import (
        deregister_loader_plugin_path,
        register_creator_plugin_path,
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
    from ayon_maya.api.pipeline import CREATE_PATH, LOAD_PATH, PUBLISH_PATH

    tmpdir = tempfile.mkdtemp(prefix="ayon_reference_bench_")
    legacy_dir = os.path.join(tmpdir, "legacy")
    os.makedirs(legacy_dir)
    write_legacy_loader(legacy_dir, args.legacy_ref)
    paths = export_files(tmpdir)

    host = MayaHost()
    register_host(host)
    register_load_plugin_path(LOAD_PATH)
    register_creator_plugin_path(CREATE_PATH)
    pyblish.api.register_plugin_path(PUBLISH_PATH)
    # Warm up, so neither side pays for the first plugin load or settings
    #   request
    cmds.loadPlugin("AbcImport", quiet=True)
    get_project_settings(args.project)

    load_context = LoadContext(host)
    model_context = get_context(load_context, args.project, "model")
    rig_context = get_context(load_context, args.project, "rig")
    path_by_repre_id = {
        model_context.representation_id: paths["model"],
        rig_context.representation_id: paths["rig"],
    }
    timings = Timings()
    count = args.count
    rig_count = args.rig_count

    # --- Legacy loader, as ayon-core develop calls it
    register_loader_plugin_path(legacy_dir)
    legacy_cls = next(
        plugin for plugin in discover_loader_plugins()
        if plugin.__name__ == "ReferenceLoader"
    )
    legacy_cls.filepath_from_context = classmethod(
        lambda cls, ctx: path_by_repre_id[ctx["representation"]["id"]]
    )

    for label, context, amount in (
        ("model", model_context, count),
        ("rig", rig_context, rig_count),
    ):
        cmds.file(new=True, force=True)
        legacy_context = context.to_legacy_dict()
        timings.measure(
            f"legacy load {amount} {label}",
            lambda: [
                load_with_repre_context(legacy_cls, legacy_context)
                for _ in range(amount)
            ],
        )
        assert count_containers(host) == amount
        records = list(host.get_containers())
        timings.measure(
            f"legacy update {amount} {label} (loader only)",
            lambda: [
                legacy_cls().update(record, legacy_context)
                for record in records
            ],
        )
        timings.measure(
            f"legacy remove {amount} {label}"
            " (remove_container, as scene inventory)",
            lambda: [remove_container(record) for record in records],
        )
        assert count_containers(host) == 0, count_containers(host)
    deregister_loader_plugin_path(legacy_dir)

    # --- New load plugin through LoadContext
    load_context = LoadContext(host)
    plugin = load_context.get_plugin("ReferenceLoader")
    assert not isinstance(plugin, LegacyLoadPlugin), plugin
    plugin.filepath_from_context = (
        lambda ctx: path_by_repre_id[ctx.representation_id]
    )
    for label, context, amount in (
        ("model", model_context, count),
        ("rig", rig_context, rig_count),
    ):
        cmds.file(new=True, force=True)
        load_context.reset_containers()
        result = timings.measure(
            f"new load {amount} {label}",
            lambda: load_context.load_representations(
                "ReferenceLoader",
                [LoadItem(context) for _ in range(amount)],
            ),
        )
        assert result.success, result.errors[0].traceback
        assert count_containers(host) == amount
        load_context.reset_containers()
        containers = list(load_context.get_containers().values())
        result = timings.measure(
            f"new update {amount} {label} (loader only)",
            lambda: load_context.change_representations(
                [(container, context) for container in containers]
            ),
        )
        assert result.success, result.errors[0].traceback
        load_context.reset_containers()
        containers = list(load_context.get_containers().values())
        result = timings.measure(
            f"new remove {amount} {label} (LoadContext)",
            lambda: load_context.remove_containers(containers),
        )
        assert count_containers(host) == 0, count_containers(host)
        if not result.success:
            print("  remove errors:", {e.error for e in result.errors})

    print()
    print(f"Maya {cmds.about(version=True)}, {count} models, {rig_count} rigs")
    for label, seconds in timings.rows:
        print(f"  {seconds:8.3f}s  {label}")


if __name__ == "__main__":
    main()
    maya.standalone.uninitialize()
