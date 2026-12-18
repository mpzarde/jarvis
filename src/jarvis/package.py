"""Build the Jarvis plugin as a zip to upload to claude.ai (Customize > Plugins >
Upload plugin). From there it syncs to the Claude desktop app's chat, Code tab
and Cowork, and to Claude Code. Works from a source checkout or an installed
copy (which carries the manifest as jarvis/_plugin/plugin.json)."""

from __future__ import annotations

import json
import re
import zipfile
from datetime import datetime
from pathlib import Path

# Frontmatter keys claude.ai accepts on upload; any other key fails the upload.
ALLOWED_KEYS = {"name", "description", "license", "allowed-tools", "compatibility", "metadata"}
NAME_RE = re.compile(r"^[a-z0-9-]{1,64}$")
MAX_DESCRIPTION = 1024


class PackageError(Exception):
    pass


UPLOAD_STEPS = (
    "To use Jarvis's skills in the Claude desktop app (chat, Code tab, Cowork), upload "
    "{zip} at claude.ai or in the app: Customize > Plugins > Add > Upload plugin, then "
    "turn it on. Optional; upload it again after upgrading Jarvis."
)


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def sources() -> tuple[Path, Path]:
    """The plugin manifest and skills folder: this checkout's, else the installed copies."""
    root = repo_root()
    manifest = root / ".claude-plugin" / "plugin.json"
    if manifest.is_file() and (root / "skills").is_dir():
        return manifest, root / "skills"
    here = Path(__file__).parent
    return here / "_plugin" / "plugin.json", here / "_skills"


def default_out_dir(home: Path | None = None) -> Path:
    """dist/ in a checkout; otherwise Downloads, easy to find in the upload dialog."""
    root = repo_root()
    if (root / ".claude-plugin" / "plugin.json").is_file():
        return root / "dist"
    home = home or Path.home()
    return home / "Downloads" if (home / "Downloads").is_dir() else home


def frontmatter(text: str) -> dict[str, str]:
    """Top-level keys of a SKILL.md's YAML frontmatter (values on one line)."""
    if not text.startswith("---\n"):
        return {}
    header, sep, _ = text[4:].partition("\n---\n")
    if not sep:
        return {}
    keys = {}
    for line in header.splitlines():
        if line and not line[0].isspace() and ":" in line:
            key, _, value = line.partition(":")
            keys[key.strip()] = value.strip()
    return keys


def check_skill(folder: str, text: str) -> list[str]:
    """Problems that would make claude.ai refuse this skill."""
    meta = frontmatter(text)
    problems = []
    if not meta:
        return [f"{folder}: no frontmatter"]
    extra = sorted(set(meta) - ALLOWED_KEYS)
    if extra:
        problems.append(f"{folder}: keys claude.ai rejects: {', '.join(extra)}")
    name = meta.get("name", "")
    if not NAME_RE.match(name):
        problems.append(f"{folder}: name {name!r} must be lowercase letters, digits, hyphens")
    elif name != folder:
        problems.append(f"{folder}: name {name!r} must match the folder")
    description = meta.get("description", "")
    if not description:
        problems.append(f"{folder}: no description")
    elif re.search(r"<[^>]*>", description):
        problems.append(f"{folder}: description can't contain XML tags such as <name>")
    elif len(description) > MAX_DESCRIPTION:
        problems.append(f"{folder}: description over {MAX_DESCRIPTION} characters")
    return problems


def build(out_dir: Path, manifest_path: Path | None = None, skills_dir: Path | None = None) -> Path:
    """Write <out_dir>/jarvis-<version>.zip holding the plugin folder: its
    .claude-plugin/plugin.json (and icon.png, serve.sh), and skills/. Raises PackageError if a skill
    would be refused."""
    if manifest_path is None or skills_dir is None:
        manifest_path, skills_dir = sources()
    if not manifest_path.is_file():
        raise PackageError(f"no plugin manifest at {manifest_path}; reinstall Jarvis")
    manifest = json.loads(manifest_path.read_text())
    name, version = manifest["name"], manifest.get("version", "0")

    problems = []
    for skill in sorted(skills_dir.glob("*/SKILL.md")):
        problems += check_skill(skill.parent.name, skill.read_text())
    if problems:
        raise PackageError("; ".join(problems))

    # The icon and the server's launcher sit beside the manifest, here and installed.
    files = [(manifest_path, ".claude-plugin/plugin.json")]
    for extra in ("icon.png", "serve.sh"):
        if (manifest_path.parent / extra).is_file():
            files.append((manifest_path.parent / extra, f".claude-plugin/{extra}"))
    files += [
        (p, f"skills/{p.relative_to(skills_dir).as_posix()}")
        for p in sorted(skills_dir.rglob("*"))
        if p.is_file() and p.name != ".DS_Store" and "__pycache__" not in p.parts
    ]
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{name}-{version}.zip"
    # Every entry gets the build time, so the upload reads as new, not as the
    # date a skill was last edited.
    stamp = datetime.now().timetuple()[:6]
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for path, arcname in files:
            info = zipfile.ZipInfo(f"{name}/{arcname}", date_time=stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, path.read_bytes())
    return target


def offer(out_dir: Path | None = None) -> dict:
    """Build the zip for the user to upload if they want; never fails a connect."""
    try:
        target = build(out_dir or default_out_dir())
    except (PackageError, OSError, ValueError, KeyError) as exc:
        return {"ok": False, "error": f"couldn't build the plugin zip: {exc}"}
    return {"ok": True, "zip": str(target), "tell_user": UPLOAD_STEPS.format(zip=target)}
