"""The Jarvis MCP server: a few coarse tools over the core.

Tools are thin: argument names and descriptions for the model, then a call into
`Jarvis`. Keep logic and safety rules in core.py so every front end shares them.
Skills reach Claude Code through the plugin (see .claude-plugin/), not as prompts.
"""

from __future__ import annotations

import functools
import sys
import threading
from collections.abc import Callable
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from . import __version__
from .config import ConfigError, load
from .core import Jarvis, JarvisError

INSTRUCTIONS = """\
Jarvis does what Claude's connectors don't. `publish` posts a finished piece of
writing to one of the user's configured destinations (`destinations` lists
them). Publish only when the user has said to publish that exact text; use
`draft: true` when they want to look at it first. Jarvis never edits or deletes
a post.
"""

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=True)


def _agent_errors(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Show JarvisError text to the agent. Other exceptions stay server-side (MCP default)."""

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return fn(*args, **kwargs)
        except JarvisError as exc:
            raise ToolError(str(exc)) from exc

    return wrapper


class LiveJarvis:
    """The Jarvis the tools use, rebuilt when the config file changes.

    An agent keeps one server running for a whole session; without this, a
    destination added mid-session (`jarvis setup add`) would stay invisible until
    the agent restarts. A config that fails to load leaves the last good one in use.
    """

    def __init__(self, jarvis: Jarvis):
        self._jarvis = jarvis
        self._stamp = self._mtime()
        self._lock = threading.Lock()
        self.reload_error: str | None = None

    def _mtime(self) -> int | None:
        try:
            return self._jarvis.config.path.stat().st_mtime_ns
        except OSError:
            return None

    def current(self) -> Jarvis:
        with self._lock:
            stamp = self._mtime()
            if stamp is not None and stamp != self._stamp:
                self._stamp = stamp
                try:
                    self._jarvis = Jarvis(load(self._jarvis.config.path))
                    self.reload_error = None
                except ConfigError as exc:
                    self.reload_error = str(exc)
                    print(f"jarvis: config changed but not reloaded: {exc}", file=sys.stderr)
            return self._jarvis

    def __getattr__(self, name: str) -> Any:
        return getattr(self.current(), name)


def build(jarvis: Jarvis) -> MCPServer:
    mcp = MCPServer(name="jarvis", version=__version__, instructions=INSTRUCTIONS)
    jarvis = LiveJarvis(jarvis)  # type: ignore[assignment]

    @mcp.tool(annotations=READ_ONLY)
    @_agent_errors
    def destinations(
        check: Annotated[bool, Field(description="Contact each destination to test it")] = False,
    ) -> dict[str, Any]:
        """List the places `publish` can post to, with their status."""
        return {"destinations": jarvis.providers(check=check)}

    @mcp.tool(annotations=ToolAnnotations(destructive_hint=False, open_world_hint=True))
    @_agent_errors
    def publish(
        destination: Annotated[
            str, Field(description="A destination from `destinations`, e.g. publish.blog")
        ],
        title: Annotated[str, Field(description="The post's title")],
        body: Annotated[str, Field(description="The post in Markdown, without the title")],
        draft: Annotated[
            bool,
            Field(
                description="true: save as an unlisted draft in the account for the user to "
                "check; false: post it to the blog now"
            ),
        ] = False,
    ) -> dict[str, Any]:
        """Post a finished piece of writing. Only when the user said to publish this text.
        Returns the post's link. Never edits or deletes an existing post."""
        return jarvis.publish(destination, title, body, draft)

    return mcp
