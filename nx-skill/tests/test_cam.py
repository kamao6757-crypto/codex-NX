"""Verify CAM parts are published only when the batch operation succeeds."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from nx_skill import cam
from nx_skill.config import Settings
from nx_skill.contracts import InvalidArgument, SkillError
from nx_skill.discovery import NxInstall
from nx_skill.journal import JournalRunner


@pytest.mark.parametrize("outcome", ["success", "nx_failure", "output_collision"])
def test_cam_publishes_new_part_without_overwriting(tmp_path, monkeypatch, outcome):
    source = tmp_path / "input.prt"
    source.write_bytes(b"original")
    output = tmp_path / "programmed.prt"
    runner = JournalRunner(NxInstall(tmp_path), Settings(workspace=tmp_path))
    recipe = {"part": source.name, "output": output.name, "operations": [{"operation": "5X_CONTOUR"}]}

    def run(journal, *, timeout):
        assert timeout > 0 and journal.is_file()
        request = json.loads((journal.parent / "request.json").read_text(encoding="utf-8"))
        assert Path(request["part"]) == source
        staged = Path(request["output"])
        assert staged != output and staged.parent == journal.parent
        assert request["operations"] == recipe["operations"]
        staged.write_bytes(b"programmed")
        result = {"operations": [{"name": "5X_CONTOUR", "hasToolpath": True}]}
        if outcome == "nx_failure":
            result = {"error": "NX could not generate a toolpath"}
        if outcome == "output_collision":
            output.write_bytes(b"other operation")
        (journal.parent / "result.json").write_text(json.dumps(result), encoding="utf-8")

    monkeypatch.setattr(runner, "run", run)

    if outcome == "nx_failure":
        with pytest.raises(SkillError, match="could not generate"):
            cam.program(runner, recipe)
        assert not output.exists()
    elif outcome == "output_collision":
        with pytest.raises(InvalidArgument, match="already exists"):
            cam.program(runner, recipe)
        assert output.read_bytes() == b"other operation"
    else:
        assert cam.program(runner, recipe)["operations"][0]["hasToolpath"]
        assert output.read_bytes() == b"programmed"

    assert source.read_bytes() == b"original"
    assert list(tmp_path.glob(".nx-cam-*")) == []
