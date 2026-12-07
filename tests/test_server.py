import asyncio

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from conftest import BASE, make_config
from jarvis.core import Jarvis
from jarvis.server import build

TOOLS = {
    "providers",
    "gather",
    "read",
    "act",
    "add_todo",
    "draft_reply",
    "store_get",
    "store_search",
    "store_put",
    "deliver",
}


def server(tmp_path, extra=""):
    skills = tmp_path / "skills" / "morning"
    skills.mkdir(parents=True)
    (skills / "SKILL.md").write_text(
        "---\nname: morning\ndescription: The brief.\n---\n\n# Steps\nDo it.\n"
    )
    cfg = make_config(tmp_path, f'skills_dir = "{tmp_path}/skills"\n' + BASE + extra)
    return build(Jarvis(cfg))


def test_tools_and_prompts(tmp_path):
    srv = server(tmp_path)
    tools = asyncio.run(srv.list_tools())
    assert {t.name for t in tools} == TOOLS
    prompts = asyncio.run(srv.list_prompts())
    assert [(p.name, p.description) for p in prompts] == [("morning", "The brief.")]


def test_gather_through_mcp(tmp_path):
    result = asyncio.run(server(tmp_path).call_tool("gather", {"categories": ["calendar"]}))
    assert not result.is_error
    assert result.structured_content["items"][0]["title"] == "Dentist"


def test_act_refusal_reaches_the_agent_as_tool_error(tmp_path):
    args = {"provider": "mail.home", "action": "archive", "ids": ["1"]}
    with pytest.raises(ToolError, match="nothing was changed"):
        asyncio.run(server(tmp_path).call_tool("act", args))
