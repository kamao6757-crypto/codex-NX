"""Import a checksum-pinned NX Skill release, or check that both entry points agree."""

from __future__ import annotations

import argparse
import io
import json
import re
import stat
from hashlib import sha256
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "nx-skill"
REPOSITORY = "https://github.com/kamao6757-crypto/codex-NX"


def import_zip(path: Path, checksum: str) -> None:
    payload = path.read_bytes()
    if sha256(payload).hexdigest() != checksum.lower():
        raise SystemExit("SHA-256 mismatch. No files imported.")
    # Always use a new destination so obsolete files and local changes are never mixed in.
    if PACKAGE.exists():
        raise SystemExit("Move the current nx-skill directory aside before importing a replacement.")
    with ZipFile(io.BytesIO(payload)) as archive:
        files = {}
        for item in archive.infolist():
            name = PurePosixPath(item.filename)
            if (not name.parts or name.parts[0] != "nx-skill" or ".." in name.parts
                    or "\\" in item.filename or ":" in item.filename
                    or any(part.startswith(".git") and part != ".gitignore" for part in name.parts)
                    or stat.S_ISLNK(item.external_attr >> 16)
                    or name.suffix.lower() in {".dll", ".exe", ".prt", ".nc", ".pyc", ".whl", ".zip"}):
                raise SystemExit(f"Unexpected release path {item.filename!r}")
            if item.is_dir():
                continue
            target = ROOT.joinpath(*name.parts)
            if PACKAGE not in target.resolve().parents or target in files:
                raise SystemExit(f"Duplicate or unsafe release path {item.filename!r}")
            files[target] = archive.read(item)
        for required in ("SKILL.md", ".codex-plugin/plugin.json", ".mcp.json", "src/nx_skill/mcp.py"):
            if PACKAGE / required not in files:
                raise SystemExit(f"Missing {required} in release archive.")
        for target, data in files.items():
            target.parent.mkdir(exist_ok=True, parents=True)
            with target.open("xb") as handle:
                handle.write(data)


def root_files() -> dict[Path, str]:
    plugin = json.loads((PACKAGE / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
    plugin.update(homepage=REPOSITORY, repository=REPOSITORY, skills="./skills/", mcpServers="./.mcp.json")
    plugin["interface"].update(composerIcon="./assets/icon.png", logo="./assets/logo.png")

    mcp = json.loads((PACKAGE / ".mcp.json").read_text(encoding="utf-8"))
    if set(mcp["mcpServers"]) != {"nx"}:
        raise SystemExit("Unexpected MCP server set in upstream package.")
    mcp["mcpServers"]["nx"]["cwd"] = "nx-skill"
    skill = (PACKAGE / "SKILL.md").read_text(encoding="utf-8")
    skill = re.sub(r"\]\((?=(?:examples|docs)/)", "](../../nx-skill/", skill)
    return {
        ROOT / ".codex-plugin/plugin.json": json.dumps(plugin, ensure_ascii=False, indent=2) + "\n",
        ROOT / ".mcp.json": json.dumps(mcp, ensure_ascii=False, indent=2) + "\n",
        ROOT / "skills/nx/SKILL.md": skill,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, nargs="?", help="NX Skill release ZIP. Omit to check the checkout.")
    parser.add_argument("--sha256", help="SHA-256 for that ZIP from the release checksums.")
    args = parser.parse_args()
    if bool(args.archive) != bool(args.sha256):
        parser.error("Supply both the release archive and --sha256, or neither.")
    if args.archive:
        import_zip(args.archive, args.sha256)
    for path, text in root_files().items():
        if args.archive:
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(text, encoding="utf-8")
        if path.read_text(encoding="utf-8") != text:
            raise SystemExit(f"{path.relative_to(ROOT)} is out of sync with nx-skill.")
    print("NX plugin metadata, MCP configuration and skill are in sync.")


if __name__ == "__main__":
    main()
