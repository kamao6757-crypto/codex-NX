"""Offline checks for NX batch launches from a long-lived MCP server."""

import subprocess

import pytest

from nx_skill import journal


def test_batch_journal_does_not_inherit_mcp_stdin(fake_install, monkeypatch):
    runner = journal.JournalRunner(*fake_install)
    path = runner.write_journal("probe.py", "pass\n")
    monkeypatch.setattr(journal, "_windows_license_server", lambda: None)

    def fake_run(command, *, stdin=None, **kwargs):
        assert stdin == subprocess.DEVNULL
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(journal.subprocess, "run", fake_run)
    assert runner.run(path).ok


@pytest.mark.parametrize(
    "process_value, lookup_value, expected",
    [
        (None, "fallback", "fallback"),
        ("", "fallback", "fallback"),
        ("  ", "fallback", "fallback"),
        ("explicit", "fallback", "explicit"),
        (None, None, None),
        (None, "", None),
    ],
)
def test_license_server_precedence(fake_install, monkeypatch, process_value, lookup_value, expected):
    key = "SPLM_LICENSE_SERVER"
    if process_value is None:
        monkeypatch.delenv(key, raising=False)
    else:
        monkeypatch.setenv(key, process_value)
    monkeypatch.setattr(journal, "_windows_license_server", lambda: lookup_value)

    env = journal.JournalRunner(*fake_install).environment()
    if expected is None:
        present = key in env
        assert not present
    else:
        actual = env.get(key)
        assert actual == expected
