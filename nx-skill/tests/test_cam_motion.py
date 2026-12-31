"""Exercise the standalone NX journal with small synthetic CAM motion streams."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest


@pytest.fixture
def journal(monkeypatch):
    cam = NS(
        CAMSetup=NS(View=NS(ProgramOrder=1, MachineMethod=2, MachineTool=3, Geometry=4)),
        CAMObject=NS(Status=NS(Complete=0, Approved=3)),
        CamPathMotionType=NS(Cut="cut", SideCut="side", FirstCut="first", Cycle="cycle"),
        CamPathMotionShapeType=NS(Linear="line", Circular="arc", Helical="helix"),
        TurningOperation=type("TurningOperation", (), {}),
    )
    monkeypatch.setitem(sys.modules, "NXOpen", NS(CAM=cam, NXException=type("NXException", (Exception,), {})))
    monkeypatch.setitem(sys.modules, "NXOpen.CAM", cam)
    path = Path(__file__).resolve().parents[1] / "src/nx_skill/cam_journal.py.txt"
    return NS(**runpy.run_path(str(path)))


def vector(x, y, z):
    return NS(X=x, Y=y, Z=z)


X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)


class PathStub:
    def __init__(self, events):
        self.events = events
        self.NumberOfToolpathEvents = len(events)
        self.released = 0

    def IsToolpathEventAMotion(self, index):
        kind, shape, _, _ = self.events[index - 1]
        return kind != "marker", kind, shape

    def release(self):
        self.released += 1

    def GetLinearMotion(self, index):
        _, _, axis, end = self.events[index - 1]
        return NS(ToolAxis=vector(*axis), EndPoint=vector(*end), Dispose=self.release)

    GetCircularMotion = GetHelixMotion = GetLinearMotion


@pytest.mark.parametrize(("events", "evidence"), [
    ([], "indeterminate"),
    ([("cut", "spline", X, X)], "indeterminate"),
    ([("cut", "line", (0, 0, 0), X)], "indeterminate"),
    ([("cut", "line", X, X), ("side", "arc", (3, 0, 0), Y)], "fixed"),
    ([("first", "line", X, X), ("cut", "line", Y, X)], "multiple_directions"),
    ([("cycle", "line", X, X), ("cycle", "line", Z, Z)], "multiple_directions"),
    ([("first", "line", X, X), ("rapid", "line", Z, Y), ("cut", "line", Y, Z)], "multiple_directions"),
    ([("first", "arc", X, X), ("first", "helix", Y, Z)], "varying_during_cut"),
])
def test_only_translating_adjacent_cuts_count(journal, events, evidence):
    stream = PathStub(events)
    result = journal.cutting_motion(stream)
    assert result["evidence"] == evidence
    assert result["changesDuringCut"] == int(evidence == "varying_during_cut")
    assert stream.released == sum(kind != "rapid" and shape != "spline" for kind, shape, _, _ in events)


def test_4axis_checks_a_single_rotary_direction(journal):
    path = PathStub([("cut", "line", v, v) for v in (X, Y, (-1, 0, 0), (0, -1, 0))])
    data = {"cuttingMotion": journal.cutting_motion(path), "nxType": "SurfaceContour"}
    assert data["cuttingMotion"]["singleRotaryAxisCompatible"] is True
    journal.check_mode(object(), data, "4-axis-simultaneous")
    with pytest.raises(ValueError, match="single rotary"):
        journal.check_mode(object(), data, "5-axis-simultaneous")
    with pytest.raises(ValueError, match="fixed"):
        journal.check_mode(object(), data, "3+2")
    path = PathStub(path.events + [("cut", "line", Z, Z)])
    data["cuttingMotion"] = journal.cutting_motion(path)
    journal.check_mode(object(), data, "5-axis-simultaneous")
    with pytest.raises(ValueError, match="one fixed axis"):
        journal.check_mode(object(), data, "4-axis-simultaneous")


@pytest.mark.parametrize("mode", ["4-axis-simultaneous", "5-axis-simultaneous"])
def test_incomplete_evidence_cannot_satisfy_simultaneous_mode(journal, mode):
    path = PathStub([("cut", "line", v, v) for v in (X, Y, Z)] + [("cut", "unknown", Z, Y)])
    motion = journal.cutting_motion(path)
    assert motion["changesDuringCut"] == 2 and motion["unreadable"] == 1
    with pytest.raises(ValueError, match="Insufficient cutting vectors"):
        journal.check_mode(object(), {"cuttingMotion": motion}, mode)


def test_4axis_direction_check_is_independent_of_polarity(journal):
    path = PathStub([("cut", "line", v, v) for v in (X, Y, (-1, 0, 0), (0, -1, 0))])
    data = {"cuttingMotion": journal.cutting_motion(path)}
    assert data["cuttingMotion"]["inferredRotaryDirection"] == pytest.approx(Z)
    journal.check_mode(object(), data, "4-axis-simultaneous", (0, 0, -1))
    with pytest.raises(ValueError, match="differs from setup axis"):
        journal.check_mode(object(), data, "4-axis-simultaneous", X)


def test_incompatible_rotary_operations_cannot_share_a_four_axis_post(journal):
    request = {"operations": ["A", "B"], "allowedMachines": [""], "postprocessor": "MILL_4_AXIS"}
    selected = [NS(Name="A", axes=(X, Y, (-1, 0, 0))), NS(Name="B", axes=(Z, Y, (0, 0, -1)))]

    def read(op, info, measure, combined):
        stream = PathStub([("cut", "line", v, v) for v in op.axes])
        info["cuttingMotion"] = journal.cutting_motion(stream, combined)
        assert info["cuttingMotion"]["singleRotaryAxisCompatible"]

    journal.post.__globals__.update(
        selected_operations=lambda setup, request: selected,
        operation_info=lambda setup, op: dict(hasToolpath=True, status="Repost", events=3, cuttingLength=5),
        read_path=read,
    )
    with pytest.raises(ValueError, match="common rotary axis"):
        journal.post(None, request, "")


def test_generic_three_axis_post_requires_one_common_direction(journal):
    request = {"operations": ["A", "B"], "allowedMachines": [""], "postprocessor": "MILL_3_AXIS"}
    selected = [NS(Name="A", axis=X), NS(Name="B", axis=Y)]
    journal.post.__globals__.update(
        selected_operations=lambda setup, request: selected,
        operation_info=lambda setup, op: dict(hasToolpath=True, status="Repost", events=3, cuttingLength=5),
        read_path=lambda op, info, measure, combined: info.update(cuttingMotion={"evidence": "fixed", "firstAxis": op.axis}),
    )
    with pytest.raises(ValueError, match="common fixed"):
        journal.post(None, request, "")


def test_incomplete_paths_fail_even_if_nx_reports_path_exists(journal):
    valid = dict(hasToolpath=True, status="Repost", cuttingLength=5, events=2)
    assert journal.ready(valid)
    for change in (dict(cuttingLength=0), dict(cuttingLength=float("nan")), dict(status="Regen"), dict(events=0)):
        assert not journal.ready({**valid, **change})


def test_post_fails_before_export_for_wrong_machine_or_wrong_order(journal):
    request = {"operations": ["A", "B"], "allowedMachines": ["machine"]}
    with pytest.raises(ValueError, match="not registered"):
        journal.post(None, request, "other")
    journal.post.__globals__["selected_operations"] = lambda setup, request: [NS(Name="B"), NS(Name="A")]
    with pytest.raises(ValueError, match="Program Order"):
        journal.post(None, request, "machine")


def test_mixed_or_inconclusive_gouge_results_not_reported_clean(journal):
    def failed(*args):
        raise ValueError("missing license")

    result = journal.gouge_check(NS(GougeCheck=failed), [object()], [{}])
    assert result["status"] == "indeterminate"
    assert "license" in result["error"]


def test_cut_area_excludes_the_blank_when_creating_a_setup(journal):
    target = NS(GetFaces=lambda: [NS(JournalIdentifier="PART-FACE")])
    blank = NS(GetFaces=lambda: [NS(JournalIdentifier="BLANK-FACE")])
    with pytest.raises(ValueError, match="BLANK-FACE"):
        journal.select_faces([target], ["BLANK-FACE"])
    assert journal.select_faces([target, blank], ["PART-FACE"])[0].JournalIdentifier == "PART-FACE"


def test_rotary_roughing_uses_its_own_stock_and_depth(journal):
    # NX reports SurfaceContour for both rotary strategies, even when their
    # stock and depth properties live on different builders.
    op = type("SurfaceContour", (), {})()
    builder = type("RotaryRoughingBuilder", (), {})()
    journal.CAM.FeedRateUnit = NS(PerMinute=1, PerRevolution=2)
    journal.CAM.ParamValueIntent = NS(PartUnits=1)
    items = {name: NS(Value=0, Intent=0) for name in ("Part Stock", "Floor Stock", "Cut Level Distance")}
    builder.GetCustomizableItemBuilder = items.__getitem__
    builder.FeedsBuilder = NS(FeedCutBuilder=NS(Unit=1, Value=250), SpindleRpmToggle=0,
                              SpindleModeBuilder=NS(Value=0))
    builder.Commit = builder.Destroy = lambda: None
    collection = NS(CreateSurfaceContourBuilder=lambda op: builder)
    overrides = {"partStock": 0.3, "floorStock": 0.2, "depthPerCut": 1.5}
    journal.configure(None, collection, op, {"parameters": overrides})
    assert journal.read_parameters(collection, op) == dict(overrides, feedPerMinute=250)


@pytest.mark.parametrize("problem", ["invalidated", "wrong_order"])
def test_recheck_generation_before_saving(journal, problem):
    operations = [NS(Name=name, Tag=index, AskPathExists=lambda: False) for index, name in enumerate(("A", "B"))]
    setup = NS(CAMOperationCollection=None, GetRoot=lambda _: None, GenerateToolPath=lambda ops: None)
    prepared = [({"operation": op.Name}, op, None) for op in operations]
    calls = []

    def info(setup, op):
        calls.append(op.Name)
        invalid = problem == "invalidated" and op.Name == "A" and len(calls) > 2
        return dict(hasToolpath=True, status="Regen" if invalid else "Repost", cuttingLength=2, name=op.Name)

    journal.generate.__globals__.update(
        prepare_operations=lambda *args: prepared, operation_info=info,
        program_order=lambda group: reversed(operations),
        read_path=lambda op, info, measure: info.update(events=1),
    )
    with pytest.raises(ValueError, match="invalidated" if problem == "invalidated" else "Program Order"):
        journal.generate(None, setup, None, None, None)


def test_saved_rotary_axis_requires_matching_mcs_and_cutting_direction(journal):
    journal.CAM.PartAxisBuilder = NS(PartAxisOfRotationTypes=NS(Xm=0, Ym=1, Zm=2))
    journal.CAM.OrientGeometry = type("OrientGeometry", (), {})
    geometry = NS(GetParent=lambda: journal.CAM.OrientGeometry())
    op = NS(GetParent=lambda view: geometry)
    matrix = NS(Xx=0, Xy=1, Xz=0, Yx=0, Yy=0, Yz=1, Zx=1, Zy=0, Zz=0)
    groups = NS(
        CreateRotaryFinishGeometryBuilder=lambda _: NS(PartAxisBuilder=NS(AxisOfRotation=0), Destroy=lambda: None),
        CreateMillOrientGeomBuilder=lambda _: NS(Mcs=NS(Orientation=NS(Element=matrix)), Destroy=lambda: None),
    )
    part = NS(CAMSetup=NS(CAMGroupCollection=groups))
    assert journal.saved_rotary_axis(part, op, Y) == 0
    assert journal.saved_rotary_axis(part, op, X) is None


def test_recomputed_rotary_path_cannot_silently_change_axis(journal):
    op = type("SurfaceContour", (), {"Name": "ROUGH", "AskPathExists": lambda self: True})()
    setup = NS(CAMOperationCollection=None, DeleteToolPath=lambda ops: None, GenerateToolPath=lambda ops: None)
    streams = iter(((Y, Z, (0, -1, 0)), (X, Y, (-1, 0, 0))))

    def read(op, info, measure):
        assert measure
        stream = PathStub([("cut", "line", v, v) for v in next(streams)])
        info.update(events=3, cuttingMotion=journal.cutting_motion(stream))

    journal.generate.__globals__.update(
        prepare_operations=lambda *args: [({"operation": "ROUGH"}, op, None)],
        configure=lambda *args: None,
        operation_info=lambda *args: dict(hasToolpath=True, status="Repost", cuttingLength=10),
        read_path=read,
    )
    with pytest.raises(ValueError, match="differs from setup axis"):
        journal.generate(None, setup, None, None, None)
