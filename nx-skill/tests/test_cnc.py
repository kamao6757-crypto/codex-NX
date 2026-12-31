"""CNC recipe and CLI/MCP tests without an NX installation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from nx_skill import cam, cam_recipe, cli, server
from nx_skill.config import Settings
from nx_skill.contracts import InvalidArgument, SkillError, WorkspaceViolation
from nx_skill.discovery import NxInstall
from nx_skill.journal import JournalRunner
from nx_skill.modeling import route_intent

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "cam"


@pytest.mark.parametrize(("prompt", "mode"), [
    ("数控车床加工工艺", "turning"), ("车外圆，粗车和精车", "turning"), ("CNC lathe toolpath", "turning"),
    ("三轴加工中心编程", "3-axis"), ("3-axis milling", "3-axis"),
    ("4轴分度加工", "3+1"), ("3 + 2 定位", "3+2"), ("四轴联动加工", "4-axis-simultaneous"),
    ("5轴联动", "5-axis-simultaneous"), ("simultaneous five-axis machining", "5-axis-simultaneous"),
])
def test_mode_routing(prompt, mode):
    intent = route_intent(prompt).to_dict()
    assert intent["route"] == "cam"
    assert intent["machiningModes"] == [mode]


def test_no_speculative_simultaneous_or_cad_override():
    assert route_intent("五轴加工").machining_modes == ()
    assert route_intent("数控车床主轴建模").name == "modeling"
    assert route_intent("三轴加速度传感器建模").name == "modeling"
    assert route_intent("画一个 3+2 mm 的凸台").name == "modeling"
    assert route_intent("后处理有限元应力云图").name == "simulation"


def test_offline_plan_has_every_mode_and_cam_entrypoint(capsys, tmp_path, no_nx):
    prompt = "数控编程，数控车，三轴，多轴（包括联动）"
    assert cli.main(["plan", prompt]) == 0
    plan = json.loads(capsys.readouterr().out)["result"]
    assert plan["requestedModes"] == ["turning", "3-axis"]
    assert len(plan["machiningModes"]) == 6
    ctx = server.Context(Settings(workspace=tmp_path, skip_global_search=True))
    assert server.call_tool(ctx, "nx_prepare_session", {"prompt": prompt})["result"]["plan"] == plan
    tools = {tool.name: tool.schema for tool in server.TOOLS}
    for key in ("inventoryTool", "programTool", "inspectTool", "verifyTool", "postTool"):
        assert plan[key] in tools
    assert tools["nx_cam_program"]["properties"]["setup"] == plan["setupSchema"] == cam_recipe.SETUP_SCHEMA
    assert "postprocessor" in tools["nx_cam_post"]["required"]


@pytest.fixture()
def runner(tmp_path):
    (tmp_path / "source.prt").write_bytes(b"source")
    return JournalRunner(NxInstall(tmp_path / "NX"), Settings(workspace=tmp_path))


def test_inventory_filters_disabled_or_missing_posts(runner):
    root = runner.install.root / "MACH" / "resource"
    metric = root / "template_part" / "metric"
    metric.mkdir(parents=True)
    for template in ["turning", "mill_rotary", "hole_making", "centerline"]:
        (metric / (template + ".prt")).touch()
    directory = root / "postprocessor"
    directory.mkdir()
    (directory / "tool.tcl").touch()
    (directory / "tool.def").touch()
    pair = ",${UGII_CAM_POST_DIR}tool.tcl,${UGII_CAM_POST_DIR}tool.def\n"
    registry = "#disabled" + pair + "OK" + pair + "bad" + pair.replace("tool.def", "bad.def")
    (directory / "template_post.dat").write_text(registry)
    posts = root / "library" / "machine" / "installed_machines" / "sim"
    posts.mkdir(parents=True)
    (posts / "p.tcl").touch()
    (posts / "p.def").touch()
    prefix = "${UGII_CAM_LIBRARY_INSTALLED_MACHINES_DIR}sim\\p."
    (posts / "sim_fanuc.dat").write_text(f"SPECIFIC,{prefix}tcl,{prefix}def\nCSE_FILES,driver\n")
    inventory = cam.inventory(runner.install)
    assert inventory["genericPosts"] == ["OK"]
    assert inventory["machinePosts"] == {"sim_fanuc": ["SPECIFIC"]}
    assert inventory["templateParts"]["metric"] == ["centerline", "hole_making", "mill_rotary", "turning"]


@pytest.mark.parametrize("item", [
    {"operation": "A", "mode": "unknown"},
    {"operation": "A", "parameters": {"spindleRpm": True}},
    {"operation": "A", "parameters": {"spindleRpm": -1}},
    {"operation": "A", "parameters": {"partStock": float("nan")}},
    {"operation": "A", "parameters": {"depthPerCut": float("inf")}},
    {"operation": "A", "parameters": {"feedPerMinute": 50, "feedPerRevolution": 1}},
    {"operation": "A", "parameters": {"feed": 2}},
    {"operation": "A", "parameters": {"fixedToolAxis": [0, 0, 0]}},
    {"operation": "A", "mode": "5-axis-simultaneous", "parameters": {"fixedToolAxis": [1, 0, 0]}},
    {"operation": "A", "rotaryAxis": "X"},
    {"name": "A", "templateType": "turning", "templateSubtype": "ROUGH_TURN",
     "program": "P", "method": "M", "tool": "T", "geometry": "G", "mode": "3-axis"},
])
def test_malformed_operations_never_reach_nx(item):
    with pytest.raises(InvalidArgument):
        cam_recipe.operations([item])


def test_recipe_requires_units_and_distinct_names(runner):
    recipe = {"part": "source.prt", "output": "new.prt", "operations": [
        {"operation": "A", "parameters": {"feedPerRevolution": 0.1}}]}
    with pytest.raises(InvalidArgument, match="units"):
        cam.program(runner, recipe)
    with pytest.raises(InvalidArgument, match="Duplicate"):
        cam_recipe.operations([{"operation": "A"}, {"operation": "a"}])
    with pytest.raises(InvalidArgument, match="Duplicate"):
        cam.verify(runner, "source.prt", operations=["A", "A"])


def test_examples_match_public_contract(runner, monkeypatch):
    monkeypatch.setattr(cam, "_publish", lambda runner, request, output, timeout: request)
    monkeypatch.setattr(cam, "_posts", lambda install: {
        "sim08": ["5-Ax_Mill_Vertical_AC-Table_PC"], "": ["LATHE_2_AXIS", "MILL_3_AXIS", "MILL_4_AXIS"],
    })
    modes = set()
    for path in EXAMPLES.glob("*.json"):
        spec = json.loads(path.read_text(encoding="utf-8-sig"))
        (runner.settings.workspace / spec["part"]).touch()
        if "postprocessor" in spec:
            expected = ["sim08"] if spec["part"] == "sim08_cam.prt" else [""]
            assert cam.post(runner, spec)["allowedMachines"] == expected
        else:
            out = cam.program(runner, spec)
            modes.update(op["mode"] for op in out["operations"])
    assert modes == set(cam.modes())


@pytest.mark.parametrize("operation", [0, 1])
def test_rotary_rough_and_finish_require_the_setup_axis(runner, operation):
    spec = json.loads((EXAMPLES / "mill-4axis.json").read_text(encoding="utf-8"))
    spec["part"] = "source.prt"
    spec["operations"][operation]["rotaryAxis"] = "Y"
    with pytest.raises(InvalidArgument, match="must match"):
        cam.program(runner, spec)


def test_setup_normalizes_and_checks_local_axes():
    setup = json.loads((EXAMPLES / "mill-3axis.json").read_text(encoding="utf-8"))["setup"]
    assert cam_recipe.setup(dict(setup, zAxis=[0, 0, 4]))["zAxis"] == [0, 0, 1]
    for change in ({"zAxis": [1, 1, 0]}, {"blankBody": "PART"}, {"rotaryAxis": "W"}, {"tools": []},
                   {"tools": [dict(setup["tools"][0], fluteLength=70)]}, {"type": "turning"},
                   {"tools": [dict(setup["tools"][0], number=0)]},
                   {"tools": setup["tools"] + [dict(setup["tools"][0], name="SECOND")]}):
        with pytest.raises(InvalidArgument):
            cam_recipe.setup(dict(setup, **change))


def test_cli_and_mcp_have_one_recipe_contract(fake_install, monkeypatch, capsys):
    install, settings = fake_install
    settings.ensure_workspace()
    (settings.workspace / "setup.prt").touch()
    ctx = server.Context(settings)
    seen = []

    def simulate(self, journal, *, timeout):
        request = json.loads(journal.with_name("request.json").read_text(encoding="utf-8"))
        seen.append(request)
        assert timeout == 120
        if "output" in request:
            Path(request["output"]).write_bytes(b"new")
        journal.with_name("result.json").write_text('{"operations":[]}', encoding="utf-8")

    monkeypatch.setattr(JournalRunner, "run", simulate)
    op = {"operation": "Part", "mode": "3+2", "parameters": {"fixedToolAxis": [0, 2, 0]}}
    recipe = {"part": "setup.prt", "output": "new.prt", "operations": [op], "units": "mm"}
    result = server.call_tool(ctx, "nx_cam_program", {**recipe, "timeout": 120})
    assert result["ok"], result
    assert seen[0]["operations"][0]["parameters"]["fixedToolAxis"] == [0, 1, 0]
    assert cli.main(["--nx-root", str(install.root), "--workspace", str(settings.workspace), "cam", "verify",
                     "new.prt", "--operation", "Part", "--timeout", "120", "--gouge-check"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"]
    assert seen[-1]["action"] == "verify" and seen[-1]["operations"] == ["Part"] and seen[-1]["gougeCheck"]
    assert not server.call_tool(ctx, "nx_cam_inspect", {"part": "../outside.prt"})["ok"]
    assert len(seen) == 2


@pytest.mark.parametrize("outcome", ["success", "empty", "warning", "nx_error", "race"])
def test_post_validates_before_publication(runner, monkeypatch, outcome):
    recipe = dict(part="source.prt", output="review.nc", operations=["A"], postprocessor="SIM_POST", units="mm")
    monkeypatch.setattr(cam, "_posts", lambda install: {"machine": ["SIM_POST"]})
    output = runner.settings.workspace / "review.nc"

    def run(journal, *, timeout):
        request = json.loads(journal.with_name("request.json").read_text(encoding="utf-8"))
        assert request["allowedMachines"] == ["machine"] and request["action"] == "post"
        assert request["outputUnits"] == "mm"
        staged = Path(request["output"])
        staged.write_bytes(b"" if outcome == "empty" else b"test output")
        if outcome == "race":
            output.write_bytes(b"other")
        if outcome == "warning":
            staged.with_name("review_warning.out").write_text("post warning")
        data = {"error": "invalid post"} if outcome == "nx_error" else {"operations": ["A"]}
        journal.with_name("result.json").write_text(json.dumps(data), encoding="utf-8")

    monkeypatch.setattr(runner, "run", run)
    with pytest.raises(InvalidArgument):
        cam.post(runner, dict(recipe, postprocessor="bad.tcl"))
    with pytest.raises(WorkspaceViolation):
        cam.post(runner, dict(recipe, output="../unsafe.nc"))
    with pytest.raises(InvalidArgument):
        cam.post(runner, dict(recipe, output="new.prt"))
    if outcome == "success":
        result = cam.post(runner, recipe)
        assert output.read_bytes() == b"test output"
        assert result["reviewRequired"] and result["machineSimulation"] == "not_run"
    else:
        with pytest.raises(SkillError) as failure:
            cam.post(runner, recipe)
        assert failure.value.execution_state == ("not_started" if outcome == "race" else "failed")
        if outcome == "race":
            assert output.read_bytes() == b"other"
        else:
            assert not output.exists()
    assert (runner.settings.workspace / "source.prt").read_bytes() == b"source"
    assert not list(runner.settings.workspace.glob(".nx-cam-*"))
