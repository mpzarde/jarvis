"""`jarvis`: admin commands for humans and launchd. Agents use the MCP server.

jarvis serve                 run the MCP server on stdio
jarvis providers             check every provider
jarvis call <tool> [JSON]    call one MCP tool by hand, e.g. jarvis call gather '{"since":"2d"}'
jarvis init                  write a starter config
jarvis secret set <ref>      store a secret in the OS keyring
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import sys
from importlib.resources import files
from pathlib import Path

from . import config as config_mod
from . import secrets
from .core import Jarvis


def _jarvis(args) -> Jarvis:
    return Jarvis(config_mod.load(args.config))


def cmd_serve(args) -> int:
    if args.http:
        print("HTTP transport is not built yet (build step 7). Use stdio.", file=sys.stderr)
        return 2
    from .server import build

    build(_jarvis(args)).run("stdio")
    return 0


def cmd_providers(args) -> int:
    jarvis = _jarvis(args)
    rows = jarvis.providers(check=not args.no_check)
    if args.json:
        print(json.dumps({"mode": jarvis.config.mode, "providers": rows}, indent=2))
        return 0
    print(f"mode: {jarvis.config.mode}   config: {jarvis.config.path}")
    for row in rows:
        line = f"  {row['name']:<24} {row['type']:<10} {row['status']}"
        if row.get("error"):
            line += f"  ({row['error']})"
        print(line)
    return 1 if any(r["status"] in ("broken", "unreachable") for r in rows) else 0


def cmd_call(args) -> int:
    from .server import build

    try:
        arguments = json.loads(args.arguments) if args.arguments else {}
    except json.JSONDecodeError as exc:
        print(f"arguments must be a JSON object: {exc}", file=sys.stderr)
        return 2
    from mcp.server.mcpserver.exceptions import ToolError

    server = build(_jarvis(args))
    try:
        result = asyncio.run(server.call_tool(args.tool, arguments))
    except ToolError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    payload = getattr(result, "structured_content", None)
    if payload is None:
        payload = [getattr(block, "text", str(block)) for block in result.content]
    print(json.dumps(payload, indent=2, default=str))
    return 1 if getattr(result, "is_error", False) else 0


def cmd_init(args) -> int:
    path = (args.config or config_mod.default_path()).expanduser()
    if path.exists() and not args.force:
        print(f"{path} exists; not overwriting (use --force)", file=sys.stderr)
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(files("jarvis").joinpath("config.example.toml").read_text())
    print(f"wrote {path}; edit it, then run: jarvis secret set <ref> and jarvis providers")
    return 0


def cmd_secret(args) -> int:
    value = getpass.getpass(f"value for {args.ref}: ")
    if not value:
        print("empty; nothing stored", file=sys.stderr)
        return 1
    secrets.store(args.ref, value)
    print(f"stored {args.ref}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jarvis", description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--config",
        type=Path,
        help="config file (default $JARVIS_CONFIG or ~/.config/jarvis/config.toml)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("serve", help="run the MCP server")
    p.add_argument("--http", action="store_true", help="streamable HTTP (not built yet)")
    p.set_defaults(fn=cmd_serve)

    p = sub.add_parser("providers", help="list and check providers")
    p.add_argument("--no-check", action="store_true", help="don't contact providers")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_providers)

    p = sub.add_parser("call", help="call one MCP tool by hand")
    p.add_argument("tool")
    p.add_argument("arguments", nargs="?", help="JSON object of arguments")
    p.set_defaults(fn=cmd_call)

    p = sub.add_parser("init", help="write a starter config")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_init)

    p = sub.add_parser("secret", help="manage keyring secrets")
    ssub = p.add_subparsers(dest="action", required=True)
    s = ssub.add_parser("set", help="store a secret, e.g. keychain:jarvis/gmail")
    s.add_argument("ref")
    s.set_defaults(fn=cmd_secret)

    args = parser.parse_args(argv)
    try:
        return args.fn(args)
    except (config_mod.ConfigError, secrets.SecretError) as exc:
        print(exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
