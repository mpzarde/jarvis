import asyncio
import os

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from conftest import BASE, POSTED, make_config
from jarvis.core import Jarvis
from jarvis.server import LiveJarvis, build


def server(tmp_path, extra=""):
    return build(Jarvis(make_config(tmp_path, BASE + extra)))


def test_tools(tmp_path):
    tools = asyncio.run(server(tmp_path).list_tools())
    assert {t.name for t in tools} == {"settings", "configure", "publish"}
    assert asyncio.run(server(tmp_path).list_prompts()) == []


def test_publish_through_mcp(tmp_path):
    args = {"destination": "publish.blog", "title": "T", "body": "B", "draft": True}
    result = asyncio.run(server(tmp_path).call_tool("publish", args))
    assert not result.is_error
    assert result.structured_content["url"] == "https://blog.example/1"
    assert POSTED[0]["draft"] is True


def test_refusal_reaches_the_agent_as_tool_error(tmp_path):
    args = {"destination": "publish.nope", "title": "T", "body": "B"}
    with pytest.raises(ToolError, match="unknown destination"):
        asyncio.run(server(tmp_path).call_tool("publish", args))


def test_server_picks_up_config_changes(tmp_path):
    live = LiveJarvis(Jarvis(make_config(tmp_path, BASE)))
    assert live.destinations() == ["publish.blog"]
    path = tmp_path / "config.toml"
    path.write_text(path.read_text() + '\n[publish.second]\ntype = "fake-blog"\n')
    os.utime(path, ns=(1, 1))  # a different mtime, however fast the test runs
    assert live.destinations() == ["publish.blog", "publish.second"]

    path.write_text("not = [valid")
    os.utime(path, ns=(2, 2))
    assert live.destinations() == ["publish.blog", "publish.second"]  # last good config kept
    assert "invalid TOML" in live.reload_error
