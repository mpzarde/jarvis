import json
import zipfile

import pytest

from jarvis import package

GOOD = "---\nname: {n}\ndescription: Does a thing.\n---\nBody\n"


def _repo(tmp_path, skills):
    (tmp_path / ".claude-plugin").mkdir()
    (tmp_path / ".claude-plugin" / "plugin.json").write_text(
        json.dumps({"name": "jarvis", "version": "1.2.3", "skills": "./skills/"})
    )
    for folder, text in skills.items():
        (tmp_path / "skills" / folder).mkdir(parents=True)
        (tmp_path / "skills" / folder / "SKILL.md").write_text(text)
    return tmp_path


def test_build_zips_manifest_and_skills(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    _repo(root, {"blog": GOOD.format(n="blog"), "kb-ask": GOOD.format(n="kb-ask")})
    target = package.build(
        tmp_path / "dist", root / ".claude-plugin" / "plugin.json", root / "skills"
    )
    assert target.name == "jarvis-1.2.3.zip"
    stamps = {i.date_time[:3] for i in zipfile.ZipFile(target).infolist()}
    assert len(stamps) == 1  # every entry carries the build date
    names = zipfile.ZipFile(target).namelist()
    assert names == [
        "jarvis/.claude-plugin/plugin.json",
        "jarvis/skills/blog/SKILL.md",
        "jarvis/skills/kb-ask/SKILL.md",
    ]


def test_build_refuses_keys_claude_ai_rejects(tmp_path):
    bad = "---\nname: blog\ndescription: x\nargument-hint: [topic]\n---\n"
    _repo(tmp_path, {"blog": bad})
    with pytest.raises(package.PackageError, match="argument-hint"):
        package.build(
            tmp_path / "dist", tmp_path / ".claude-plugin" / "plugin.json", tmp_path / "skills"
        )


@pytest.mark.parametrize(
    "folder,text,problem",
    [
        ("blog", "no frontmatter", "no frontmatter"),
        ("blog", GOOD.format(n="Blog"), "lowercase"),
        ("blog", GOOD.format(n="post"), "match the folder"),
        ("blog", "---\nname: blog\n---\n", "no description"),
        ("blog", "---\nname: blog\ndescription: where is my <post>\n---\n", "XML tags"),
        ("blog", "---\nname: blog\ndescription: " + "x" * 1025 + "\n---\n", "over 1024"),
    ],
)
def test_check_skill(folder, text, problem):
    assert any(problem in p for p in package.check_skill(folder, text))


def test_repo_skills_pass():
    root = package.repo_root()
    problems = []
    for skill in sorted((root / "skills").glob("*/SKILL.md")):
        problems += package.check_skill(skill.parent.name, skill.read_text())
    assert problems == []


def test_offer_builds_from_this_checkout(tmp_path):
    offer = package.offer(tmp_path)
    assert offer["ok"] and offer["zip"].endswith(".zip")
    assert "Upload plugin" in offer["tell_user"]
    names = zipfile.ZipFile(offer["zip"]).namelist()
    assert "jarvis/.claude-plugin/plugin.json" in names
    assert "jarvis/.claude-plugin/icon.png" in names
    assert "jarvis/.claude-plugin/serve.sh" in names


def test_offer_reports_instead_of_raising(tmp_path, monkeypatch):
    monkeypatch.setattr(package, "sources", lambda: (tmp_path / "no.json", tmp_path))
    offer = package.offer(tmp_path)
    assert not offer["ok"] and "manifest" in offer["error"]
