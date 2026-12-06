"""Skills bundled in jarvis/agent_skills/<name>/SKILL.md (the repo's .agents/skills
links here). Offered as MCP prompts and printed by `jarvis --skill`."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class Skill:
    name: str
    description: str
    body: str


BUNDLED = Path(__file__).parent / "agent_skills"


def find_dir(configured: Path | None) -> Path | None:
    """The configured skills_dir, else the skills bundled with this package."""
    if configured:
        return configured if configured.is_dir() else None
    return BUNDLED if BUNDLED.is_dir() else None


def get(name: str, directory: Path | None = None) -> str:
    """The full SKILL.md text of one skill, for `jarvis --skill`."""
    path = (directory or BUNDLED) / name / "SKILL.md"
    if not path.is_file():
        known = ", ".join(s.name for s in load(directory or BUNDLED)) or "none"
        raise KeyError(f"no skill {name!r} (known: {known})")
    return path.read_text()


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
