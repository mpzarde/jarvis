"""Skills from .agents/skills/<name>/SKILL.md, offered as MCP prompts."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class Skill:
    name: str
    description: str
    body: str


def find_dir(configured: Path | None) -> Path | None:
    """The configured skills_dir, else the nearest .agents/skills above this package or the cwd."""
    if configured:
        return configured if configured.is_dir() else None
    for start in (Path(__file__).resolve(), Path.cwd().resolve()):
        for parent in (start, *start.parents):
            candidate = parent / ".agents" / "skills"
            if candidate.is_dir():
                return candidate
    return None


def parse(name: str, text: str) -> Skill:
    description = ""
    body = text
    if text.startswith("---\n"):
        header, sep, rest = text[4:].partition("\n---\n")
        if sep:
            body = rest
            for line in header.splitlines():
                key, _, value = line.partition(":")
                if key.strip() == "name" and value.strip():
                    name = value.strip()
                elif key.strip() == "description":
                    description = value.strip()
    return Skill(name=name, description=description, body=body.strip())


def load(directory: Path | None) -> list[Skill]:
    if directory is None:
        return []
    skills = []
    for path in sorted(directory.glob("*/SKILL.md")):
        skills.append(parse(path.parent.name, path.read_text()))
    return skills
