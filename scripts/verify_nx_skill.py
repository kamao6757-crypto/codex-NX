"""Smoke-test the plugin using its actual stdio manifest, without opening NX."""

import json
import os
import re
import subprocess
from pathlib import Path

from sync_nx_skill import ROOT, root_files


def main():
    for path, expected in root_files().items():
        if path.read_text(encoding="utf-8") != expected:
            raise SystemExit(f"{path.name} differs from the installed NX Skill.")
    skill = ROOT / "skills/nx/SKILL.md"
    for link in re.findall(r"\]\(([^)]+)\)", skill.read_text(encoding="utf-8")):
        if "://" not in link and not (skill.parent / link).exists():
            raise SystemExit(f"Missing skill reference {link!r}")

    version = json.loads((ROOT / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
    mcp = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["nx"]
    env = {**os.environ, **mcp["env"], "PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1"}
    requests = [
        {"id": 1, "method": "initialize", "params": {}},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/list"},
        {"id": 3, "method": "tools/call",
         "params": {"name": "nx_route_intent", "arguments": {"prompt": "五轴联动编程"}}},
    ]
    data = "".join(json.dumps({"jsonrpc": "2.0", **msg}) + "\n" for msg in requests)
    run = subprocess.run([mcp["command"], *mcp["args"]], input=data, encoding="utf-8",
                         cwd=ROOT / mcp["cwd"], env=env, stdout=subprocess.PIPE, check=True, timeout=30)
    responses = [json.loads(line)["result"] for line in run.stdout.splitlines()]
    info = responses[0]["serverInfo"]
    if info != {"name": "nx-skill", "version": version}:
        raise SystemExit(f"Wrong server: {info}")
    tools = [entry["name"] for entry in responses[1]["tools"]]
    cam = {name for name in tools if name.startswith("nx_cam_")}
    expected = {"nx_cam_inventory", "nx_cam_inspect", "nx_cam_program", "nx_cam_verify", "nx_cam_post"}
    if cam != expected or len(set(tools)) != 29 or len(tools) != 29:
        raise SystemExit(f"Unexpected tool list: {tools}")
    route = responses[2]["structuredContent"]["result"]
    if route["route"] != "cam" or route["machiningModes"] != ["5-axis-simultaneous"]:
        raise SystemExit(f"Unexpected route: {route}")
    print(f"NX Skill {version}, {len(tools)} tools, {len(cam)} CAM tools, CNC routing OK.")


if __name__ == "__main__":
    main()
