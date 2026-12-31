"""Run native NX CAM operations on Manufacturing parts in the workspace."""

from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Mapping

from . import cam_recipe
from .cam_modes import modes
from .cam_recipe import CAM_OPERATION_SCHEMA, names, operations as _operations, text as _text
from .contracts import FAILED, InvalidArgument, SkillError, Workspace
from .discovery import NxInstall
from .journal import DEFAULT_JOURNAL_TIMEOUT, JournalRunner


class CamFailed(SkillError):
    """NX started processing but could not publish the requested result."""

    code = "NX_CAM_FAILED"

    @property
    def execution_state(self) -> str:
        return FAILED


def plan(requested: tuple[str, ...]) -> dict[str, Any]:
    """Describe the CAM workflow even on an offline planning host."""
    return {
        "mode": "cam_toolpath_programming",
        "requestedModes": list(requested),
        "machiningModes": modes(),
        "inventoryTool": "nx_cam_inventory",
        "inspectTool": "nx_cam_inspect",
        "programTool": "nx_cam_program",
        "verifyTool": "nx_cam_verify",
        "postTool": "nx_cam_post",
        "setupSchema": cam_recipe.SETUP_SCHEMA,
        "operationSchema": CAM_OPERATION_SCHEMA,
    }


def _posts(install: NxInstall) -> dict[str, list[str]]:
    """Index registered post names, never accept a script path in a recipe."""
    resource = install.root / "MACH" / "resource"
    generic = resource / "postprocessor"
    machines = resource / "library" / "machine" / "installed_machines"
    result: dict[str, list[str]] = {"": []}

    def installed(path: str, root: Path, prefix: str, suffix: str) -> bool:
        if not path.startswith(prefix) or not path.lower().endswith(suffix):
            return False
        file = (root / path[len(prefix):].replace("\\", "/")).resolve()
        return root.resolve() in file.parents and file.is_file()

    for config in [generic / "template_post.dat", *sorted(machines.glob("*/*.dat"))]:
        if not config.is_file():
            continue
        machine = "" if config.parent == generic else config.stem
        root = machines if machine else generic
        prefix = "${UGII_CAM_LIBRARY_INSTALLED_MACHINES_DIR}" if machine else "${UGII_CAM_POST_DIR}"
        for line in config.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            fields = [value.strip() for value in line.split(",")]
            if len(fields) < 3 or not fields[0] or fields[0].startswith("#"):
                continue
            if installed(fields[1], root, prefix, ".tcl") and installed(fields[2], root, prefix, ".def"):
                result.setdefault(machine, []).append(fields[0])
    return result


def inventory(install: NxInstall) -> dict[str, Any]:
    """Describe CAM resources on disk without starting NX or checking out a licence."""
    mach = install.root / "MACH"
    resource = mach / "resource"
    configuration = resource / "configuration"
    sets = resource / "template_set"
    parts = resource / "template_part"
    stubs = install.python_stubs
    posts = _posts(install)
    paths = {
        "configuration": configuration,
        "templateSets": sets,
        "templateParts": parts,
        "machineLibrary": resource / "library" / "machine" / "installed_machines",
        "postprocessor": resource / "postprocessor",
        "samples": mach / "samples" / "try_nx_cam",
        "camPythonStubs": stubs / "CAM" / "__init__.pyi" if stubs else None,
        "camCppHeaders": install.root / "UGOPEN" / "NXOpen" / "CAM_CAMSetup.hxx",
    }
    return {
        "release": install.release,
        "nxRoot": str(install.root),
        "paths": {name: str(path) if path is not None and path.exists() else None for name, path in paths.items()},
        "configurationFiles": sorted(path.name for path in configuration.glob("*.dat")),
        "templatePackageFiles": sorted(path.name for path in sets.glob("*.opt")),
        "templateParts": {
            units: sorted(path.stem for path in (parts / units).glob("*.prt"))
            for units in ("metric", "english")
        },
        "machiningModes": modes(),
        "genericPosts": posts.pop(""),
        "machinePosts": posts,
    }


def load_recipe(workspace: Workspace, path: str) -> dict[str, Any]:
    """Read the CLI recipe using the same workspace boundary as the CAM parts."""
    recipe_path = workspace.resolve(path, must_exist=True)
    try:
        recipe = json.loads(recipe_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise InvalidArgument(f"Cannot read CAM recipe {path!r}: {exc}") from exc
    if not isinstance(recipe, dict):
        raise InvalidArgument("A CAM recipe must be a JSON object.")
    return recipe


def _part_path(workspace: Workspace, value: object, field: str, *, must_exist: bool) -> Path:
    path = workspace.resolve(_text(value, field), must_exist=must_exist)
    if path.suffix.casefold() != ".prt" or (must_exist and not path.is_file()):
        raise InvalidArgument(f"{field} must be an NX .prt file inside the workspace.")
    return path


def _run(runner: JournalRunner, folder: Path, request: dict[str, Any], timeout: int) -> dict[str, Any]:
    if type(timeout) is not int or timeout <= 0:
        raise InvalidArgument("timeout must be a positive integer in seconds.")
    journal = folder / "cam_journal.py"
    journal.write_text(Path(__file__).with_name("cam_journal.py.txt").read_text(encoding="utf-8"), encoding="utf-8")
    (folder / "request.json").write_text(json.dumps(request), encoding="utf-8")
    completed = runner.run(journal, timeout=timeout)
    try:
        response = json.loads((folder / "result.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CamFailed("NX did not return a CAM result.", details=completed.to_dict()) from exc
    if "error" in response:
        raise CamFailed(response["error"], details=response.get("details"))
    return response


def inspect(runner: JournalRunner, part: str, *, faces: bool = False,
            timeout: int = DEFAULT_JOURNAL_TIMEOUT) -> dict[str, Any]:
    """Read the part's CAM groups, operation status, and active operation templates."""
    workspace = Workspace(runner.settings.workspace)
    source = _part_path(workspace, part, "part", must_exist=True)
    if not isinstance(faces, bool):
        raise InvalidArgument("faces must be a boolean.")
    with TemporaryDirectory(prefix=".nx-cam-", dir=workspace.root) as folder:
        result = _run(runner, Path(folder), {"part": str(source), "faces": faces}, timeout)
    result["machiningModes"] = modes(result.get("templates"))
    result["availablePosts"] = _posts(runner.install).get(result.get("machineLibref", ""), [])
    return result


def verify(runner: JournalRunner, part: str, *, operations: list[str] | None = None,
           gouge_check: bool = False, timeout: int = DEFAULT_JOURNAL_TIMEOUT) -> dict[str, Any]:
    """Reopen and measure selected saved operations, without saving changes."""
    workspace = Workspace(runner.settings.workspace)
    source = _part_path(workspace, part, "part", must_exist=True)
    if not isinstance(gouge_check, bool):
        raise InvalidArgument("gougeCheck must be a boolean.")
    request = {"action": "verify", "part": str(source), "gougeCheck": gouge_check}
    if operations is not None:
        request["operations"] = names(operations, "operations")
    with TemporaryDirectory(prefix=".nx-cam-", dir=workspace.root) as folder:
        return _run(runner, Path(folder), request, timeout)


def program(
    runner: JournalRunner,
    recipe: Mapping[str, Any],
    *,
    timeout: int = DEFAULT_JOURNAL_TIMEOUT,
) -> dict[str, Any]:
    """Generate requested toolpaths and publish a new .prt after all operations succeed."""
    required = {"part", "output", "operations"}
    if not required <= recipe.keys() <= required | {"units", "setup"}:
        raise InvalidArgument("CAM program requires part, output, and operations. Optional fields are setup and units.")
    workspace = Workspace(runner.settings.workspace)
    source = _part_path(workspace, recipe["part"], "part", must_exist=True)
    output = _part_path(workspace, recipe["output"], "output", must_exist=False)
    operations = _operations(recipe["operations"])
    request = {"part": str(source), "operations": operations, "outputNextToSource": output.parent == source.parent}
    if "setup" in recipe:
        request["setup"] = cam_recipe.setup(recipe["setup"])
        for spec in operations:
            if "rotaryAxis" in spec and request["setup"].get("rotaryAxis") != spec["rotaryAxis"]:
                raise InvalidArgument("Operation rotaryAxis must match the rotary setup.")
    if "units" in recipe or "setup" in recipe or any("parameters" in spec for spec in operations):
        if recipe.get("units") not in cam_recipe.UNITS["enum"]:
            raise InvalidArgument("Supply units 'mm' or 'in' with setup or operation parameters.")
        request["units"] = recipe["units"]
    return _publish(runner, request, output, timeout)


def post(runner: JournalRunner, recipe: Mapping[str, Any], *, timeout: int = DEFAULT_JOURNAL_TIMEOUT) -> dict[str, Any]:
    """Post only explicitly selected saved paths with a registered NX postprocessor."""
    if recipe.keys() != {"part", "output", "operations", "postprocessor", "units"}:
        raise InvalidArgument("CAM post requires part, output, operations, postprocessor and units.")
    workspace = Workspace(runner.settings.workspace)
    source = _part_path(workspace, recipe["part"], "part", must_exist=True)
    output = workspace.resolve(_text(recipe["output"], "output"))
    if output.suffix.lower() not in (".nc", ".tap", ".mpf", ".ptp"):
        raise InvalidArgument("Choose a new .nc, .tap, .mpf or .ptp file for the NC review output.")
    if recipe["units"] not in cam_recipe.UNITS["enum"]:
        raise InvalidArgument("Specify NC output units 'mm' or 'in'.")
    post_name = _text(recipe["postprocessor"], "postprocessor")
    posts = _posts(runner.install)
    machines = [key for key, values in posts.items() if post_name in values]
    if not machines:
        raise InvalidArgument("Unregistered NX postprocessor. Use cam inspect to list posts for the part.")
    request = {"part": str(source), "action": "post", "allowedMachines": machines, "postprocessor": post_name,
               "outputUnits": recipe["units"], "operations": names(recipe["operations"], "operations")}
    return _publish(runner, request, output, timeout)


def _publish(runner: JournalRunner, request: dict[str, Any], output: Path, timeout: int) -> dict[str, Any]:
    if output.exists():
        raise InvalidArgument(f"CAM output already exists: {output}. Choose a new name.")

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".nx-cam-", dir=output.parent) as folder:
        staged = Path(folder) / output.name
        result = _run(runner, Path(folder), {**request, "output": str(staged)}, timeout)
        if not staged.is_file() or staged.is_symlink() or not staged.stat().st_size:
            raise CamFailed(f"NX did not save a non-empty {output.suffix} file.")
        if request.get("action") == "post":
            warnings = [p.read_text(encoding="utf-8", errors="replace")[:4000] for p in staged.parent.glob("*warning*.out")
                        if p.stat().st_size]
            if warnings:
                raise CamFailed("NX postprocessor reported warnings. Check the setup before export.",
                                 details={"warnings": warnings})
            result.update({"bytes": staged.stat().st_size, "machineSimulation": "not_run", "reviewRequired": True})
        try:
            if os.name == "nt":
                staged.rename(output)  # Windows rename fails if the destination exists.
            else:
                os.link(staged, output)  # Atomic publication with no overwrite on POSIX.
        except FileExistsError as exc:
            raise InvalidArgument(f"CAM output already exists: {output}. Choose a new name.") from exc
        except OSError as exc:
            raise CamFailed(f"Cannot publish CAM output {output}: {exc}") from exc
    return {**result, "part": request["part"], "output": str(output)}
