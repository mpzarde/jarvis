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
from . import settings as settings_mod
from .config import ConfigError, load
from .core import Jarvis, JarvisError

INSTRUCTIONS = """\
Jarvis holds the user's settings and does what Claude's connectors don't.
`settings` says where the knowledge base and documents live and which blogs
`publish` reaches; skills read paths from it instead of guessing. `configure`
saves what the user tells you (ask first; never invent paths). `publish` posts a
finished piece of writing to a configured blog, only when the user has said to
publish that exact text (`draft: true` to look first); pictures on this computer
that the post shows are uploaded with it, drafts included. Jarvis never edits or
deletes a post, and never takes a password or token: the user logs in with
`jarvis setup login` in a terminal.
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

    def _config_path():
        return jarvis.config.path

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    @_agent_errors
    def settings() -> dict[str, Any]:
        """The user's settings: the knowledge base folder and vault, the documents folder
        and its areas, the blogs `publish` reaches; `to_ask`: questions for anything not
        set up yet; `problems`: what's wrong on this machine, each with a fix (`auto`:
        configure with fix=true does it; `run`: a command to run; `user`: ask the user).
        Read this before using a path."""
        from . import doctor

        try:
            found = settings_mod.current(_config_path())
            found["problems"] = [c for c in doctor.run(_config_path()) if not c["ok"]]
        except ConfigError as exc:
            raise JarvisError(str(exc)) from exc
        return found

    @mcp.tool(annotations=ToolAnnotations(destructive_hint=False, idempotent_hint=True))
    @_agent_errors
    def configure(
        kb_root: Annotated[
            str | None, Field(description="Knowledge base folder, e.g. ~/Documents/knowhow")
        ] = None,
        vault: Annotated[
            str | None, Field(description="The personal vault's name, e.g. personal")
        ] = None,
        records: Annotated[
            str | None,
            Field(description="Folder documents are filed in, e.g. iCloud Drive Records"),
        ] = None,
        areas: Annotated[
            list[str] | None, Field(description="Document areas (subfolders), e.g. Tax, Home, Car")
        ] = None,
        blog: Annotated[
            str | None, Field(description="A write.as blog's alias, to add or update it")
        ] = None,
        blog_name: Annotated[
            str | None, Field(description="Short name for that blog; default blog (publish.blog)")
        ] = None,
        blog_site: Annotated[
            str | None, Field(description="Only for a WriteFreely server: its address")
        ] = None,
        blog_url: Annotated[
            str | None, Field(description="Only if the blog has a custom domain")
        ] = None,
        create_vault: Annotated[
            bool, Field(description="Create the vault (or add what it's missing) after saving")
        ] = False,
        fix: Annotated[
            bool,
            Field(
                description="Then apply every automatic fix from `problems`: connect agents, "
                "repair the kb router and pointer, create the documents folders, set "
                "Obsidian's template folders. Installs come back in `to_run`"
            ),
        ] = False,
    ) -> dict[str, Any]:
        """Save settings the user gave you. Only the values passed change; the config is
        backed up first. Returns the settings afterwards. Never takes a password or token."""
        try:
            result = settings_mod.configure(
                _config_path(),
                kb_root=kb_root,
                vault=vault,
                records=records,
                areas=areas,
                blog=blog,
                blog_name=blog_name,
                blog_site=blog_site,
                blog_url=blog_url,
                create_vault=create_vault,
            )
            if fix and "error" not in result:
                from . import doctor

                fixed = doctor.fix(_config_path())
                result["fixed"] = fixed["fixed"]
                result["problems"] = fixed["remaining"]
                result["to_run"] = [c["run"] for c in fixed["remaining"] if c.get("run")]
        except ConfigError as exc:
            raise JarvisError(str(exc)) from exc
        if not result["ok"] and "error" in result:
            raise JarvisError(result["error"])
        return result

    @mcp.tool(annotations=ToolAnnotations(destructive_hint=False, open_world_hint=True))
    @_agent_errors
    def publish(
        destination: Annotated[
            str, Field(description="A destination from `destinations`, e.g. publish.blog")
        ],
        title: Annotated[str, Field(description="The post's title")],
        body: Annotated[
            str,
            Field(
                description="The post in Markdown, without the title. Show a picture from "
                "this computer by its full path, ![alt text](/full/path.jpg): it's uploaded "
                "without metadata (no location) and its public link put in"
            ),
        ],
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
