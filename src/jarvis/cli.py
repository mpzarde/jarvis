"""jarvis: set up and run the Jarvis MCP server. Agents use the server's tools;
this command is for setup, checks and debugging. Setup commands print JSON.

    jarvis setup                 first run: create the config and connect your agents
    jarvis connect [agent ...]   install the skills into an agent and register the server
    jarvis --skill [name]        print a skill (default: jarvis, the setup skill)
    jarvis serve                 run the MCP server on stdio
    jarvis setup <action> ...    configure Jarvis (status, types, add, secret, workflow, ...)
    jarvis providers             check every provider (human-readable)
    jarvis call <tool> k=v ...   call one MCP tool by hand (k=@file, k:=json, or -)
    jarvis run <workflow>        one unattended run, as its schedule starts it
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from . import __version__, secrets, skills
from . import config as config_mod
from . import setup as setup_mod
from .core import Jarvis


def _path(args) -> Path:
    return (args.config or config_mod.default_path()).expanduser()


def _jarvis(args) -> Jarvis:
    return Jarvis(config_mod.load(_path(args)))


def _print(data) -> None:
    print(json.dumps(data, indent=2, default=str))


def _sets(pairs: list[str]) -> dict[str, str]:
    out = {}
    for pair in pairs or []:
        key, sep, value = pair.partition("=")
        if not sep or not key:
            raise setup_mod.SetupError(f"expected key=value, got {pair!r}")
        out[key.strip()] = value
    return out


# ----- commands ------------------------------------------------------------------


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
    print(f"mode: {jarvis.config.mode}   config: {jarvis.config.path}")
    for row in rows:
        line = f"  {row['name']:<24} {row['type']:<10} {row['status']}"
        if row.get("error"):
            line += f"  ({row['error']})"
        print(line)
    return 1 if any(r["status"] in ("broken", "unreachable") for r in rows) else 0


def _json_value(raw: str):
    """JSON, or a bracketed list whose quotes the shell ate: [mail,calendar] → ["mail", "calendar"]."""
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        text = raw.strip()
        if text.startswith("[") and text.endswith("]") and '"' not in text:
            return [part.strip() for part in text[1:-1].split(",") if part.strip()]
        raise


def parse_call_args(items: list[str], stdin=None) -> dict:
    """Tool arguments without shell-quoting JSON.

    key=value      a string
    key=@file      a string read from a file
    key:=json      a JSON value: key:=3, key:='["a","b"]', key:=true
    '{"k": "v"}'   a whole JSON object
    -              a JSON object read from stdin
    """
    arguments: dict = {}
    for item in items:
        if item == "-":
            data = json.loads((stdin or sys.stdin).read() or "{}")
            if not isinstance(data, dict):
                raise ValueError("stdin must hold a JSON object")
            arguments.update(data)
        elif item.lstrip().startswith("{"):
            data = json.loads(item)
            if not isinstance(data, dict):
                raise ValueError("expected a JSON object")
            arguments.update(data)
        elif ":=" in item and item.index(":=") < item.find("=") + 1:
            key, _, raw = item.partition(":=")
            if raw.startswith("@"):
                raw = Path(raw[1:]).expanduser().read_text()
            arguments[key] = _json_value(raw)
        elif "=" in item:
            key, _, value = item.partition("=")
            if value.startswith("@"):
                value = Path(value[1:]).expanduser().read_text()
            arguments[key] = value
        else:
            raise ValueError(f"expected key=value, key:=json, a JSON object or -, got {item!r}")
    return arguments


def cmd_call(args) -> int:
    """Run one tool. Prints the result as JSON; failures print {"ok": false, "error"}."""
    from mcp.server.mcpserver.exceptions import ToolError

    from .server import build

    try:
        arguments = parse_call_args(args.arguments)
    except (ValueError, OSError) as exc:  # JSONDecodeError is a ValueError
        _print({"ok": False, "error": f"bad arguments: {exc}"})
        return 2
    server = build(_jarvis(args))
    try:
        result = asyncio.run(server.call_tool(args.tool, arguments))
    except ToolError as exc:
        _print({"ok": False, "error": str(exc)})
        return 1
    payload = getattr(result, "structured_content", None)
    if payload is None:
        payload = [getattr(block, "text", str(block)) for block in result.content]
    if getattr(result, "is_error", False):
        _print({"ok": False, "error": payload})
        return 1
    _print(payload)
    return 0


def cmd_run(args) -> int:
    from . import runs

    try:
        result = runs.run(
            config_mod.load(_path(args)), args.workflow, force=args.force, dry_run=args.dry_run
        )
    except runs.RunError as exc:
        _print({"ok": False, "error": str(exc)})
        return 2
    _print(result)
    return 1 if result.get("ok") is False else 0


def _ask(question: str) -> bool:
    answer = input(f"{question} [Y/n] ").strip().lower()
    return answer in ("", "y", "yes")


def _print_connect(result: dict) -> None:
    mark = "ok" if result.get("ok") else "FAILED"
    print(f"  {result.get('label', result['agent'])}: {mark}")
    if result.get("error"):
        print(f"    {result['error']}")
    for skill in result.get("skills", []):
        note = "linked" if skill.get("ok") else skill.get("error")
        print(f"    skill {skill['skill']}: {note}")
    mcp = result.get("mcp")
    if mcp:
        print(f"    mcp server: {mcp.get('status') or mcp.get('error')}")


def cmd_first_run(args) -> int:
    interactive = sys.stdin.isatty() and sys.stdout.isatty()
    result = setup_mod.first_run(_path(args), yes=args.yes, ask=_ask if interactive else None)
    state = "created" if result["created"] else "found"
    print(f"Config: {result['config']} ({state})")
    if not result["agents_found"]:
        print("No supported agents found (claude, codex, pi). Install one, then: jarvis connect")
    for item in result["connected"]:
        _print_connect(item)
    if result["skipped"]:
        print(f"Not connected: {', '.join(result['skipped'])} (later: jarvis connect <agent>)")
    print(
        '\nNext, in your agent, say: "set up Jarvis" to add your accounts, or '
        '"help me set up my morning brief".'
    )
    return 0 if all(c.get("ok") for c in result["connected"]) else 1


def cmd_connect(args) -> int:
    from . import agents

    names = args.agents or (
        [a.name for a in agents.detect()] if args.all or not args.agents else []
    )
    if not names:
        print("No supported agents found (claude, codex, pi).", file=sys.stderr)
        return 1
    ok = True
    for name in names:
        try:
            result = agents.connect(name, force=args.force)
        except ValueError as exc:
            print(exc, file=sys.stderr)
            return 2
        _print_connect(result)
        ok = ok and result["ok"]
    return 0 if ok else 1


def cmd_setup(args) -> int:
    path = _path(args)
    action = args.action
    if action is None:
        return cmd_first_run(args)
    if action == "status":
        result = setup_mod.status(path, check=args.check)
    elif action == "types":
        result = setup_mod.types(args.category)
    elif action == "init":
        result = setup_mod.init(path, args.timezone)
    elif action == "add":
        result = setup_mod.add(path, args.instance, args.type, args.preset, _sets(args.set))
    elif action == "set":
        result = setup_mod.set_options(path, args.instance, _sets(args.pairs))
    elif action in ("enable", "disable"):
        result = setup_mod.enable(path, args.instance, action == "enable")
    elif action == "remove":
        result = setup_mod.remove(path, args.instance)
    elif action == "secret":
        result = setup_mod.secret(path, args.instance, args.field, args.wait, args.timeout)
    elif action == "discover":
        result = setup_mod.discover(path, args.instance, args.apply)
    elif action == "check":
        result = setup_mod.check(path, args.instance)
    elif action == "deliver":
        result = setup_mod.deliver(path, args.name, args.to or [], args.file or [])
    elif action == "mode":
        result = setup_mod.set_mode(path, args.mode)
    elif action == "schedule":
        result = setup_mod.schedule(
            path,
            args.name,
            every=args.every,
            at=args.at,
            between=args.between,
            days=args.days,
            agent=args.agent,
            model=args.model,
            only_if_new=args.only_if_new,
            off=args.off,
            install=not args.no_install,
        )
    elif action == "workflow":
        sources = (
            [x.strip() for x in args.sources.split(",") if x.strip()]
            if args.sources is not None
            else None
        )
        result = setup_mod.workflow(
            path, args.name, sources, args.since, args.until, args.deliver_to, args.file
        )
    else:  # "mcp"; argparse rejects anything else
        result = setup_mod.mcp(args.client)
    _print(result)
    return 1 if result.get("ok") is False else 0


# ----- parser ----------------------------------------------------------------------


def _setup_parser(sub) -> None:
    p = sub.add_parser("setup", help="first run with no action; otherwise configure (JSON output)")
    p.add_argument("--yes", action="store_true", help="first run: connect every agent found")
    ss = p.add_subparsers(dest="action")

    s = ss.add_parser("status", help="what is configured and what to do next")
    s.add_argument("--check", action="store_true", help="also contact every provider")
    s = ss.add_parser("types", help="provider types and their setup contracts")
    s.add_argument("category", nargs="?")
    s = ss.add_parser("init", help="create a config (suggest mode, local store)")
    s.add_argument("--timezone")

    s = ss.add_parser("add", help="add a provider instance, e.g. mail.gmail")
    s.add_argument("instance")
    s.add_argument("--type", required=True)
    s.add_argument("--preset")
    s.add_argument("--set", action="append", metavar="KEY=VALUE", help="option; repeatable")
    s = ss.add_parser("set", help="change options of an instance")
    s.add_argument("instance")
    s.add_argument("pairs", nargs="+", metavar="KEY=VALUE", help="empty value removes the option")
    for name in ("enable", "disable", "remove"):
        s = ss.add_parser(name, help=f"{name} an instance")
        s.add_argument("instance")

    s = ss.add_parser("secret", help="let the user enter an instance's secret")
    s.add_argument("instance")
    s.add_argument("--field", help="secret field (default: the first)")
    s.add_argument("--wait", action="store_true", help="wait until the secret is stored")
    s.add_argument("--timeout", type=float, default=600)
    s = ss.add_parser("discover", help="probe an instance and suggest options")
    s.add_argument("instance")
    s.add_argument("--apply", action="store_true", help="write the suggestions")
    s = ss.add_parser("check", help="contact providers")
    s.add_argument("instance", nargs="?")

    s = ss.add_parser("deliver", help="where a result goes, e.g. morning")
    s.add_argument("name")
    s.add_argument("--to", action="append", metavar="PROVIDER:DEST")
    s.add_argument("--file", action="append", metavar="STORE")
    s = ss.add_parser("workflow", help="settings for a workflow, e.g. morning")
    s.add_argument("name")
    s.add_argument("--sources", help="comma-separated categories or instances; empty = all")
    s.add_argument("--since", help="window start, e.g. 24h")
    s.add_argument("--until", help="window end, e.g. today")
    s.add_argument("--deliver-to", action="append", metavar="INSTANCE:DEST")
    s.add_argument("--file", action="append", metavar="STORE")
    s = ss.add_parser("schedule", help="run a workflow on a schedule (installs an OS job)")
    s.add_argument("name")
    s.add_argument("--every", help="e.g. 15m or 2h")
    s.add_argument("--at", help="times, e.g. 10:00,14:00,18:00")
    s.add_argument("--between", help="with --every, whole hours, e.g. 07:00-22:00")
    s.add_argument("--days", help="daily, weekdays, weekends or mon,wed,fri")
    s.add_argument("--agent", help="the agent that runs it: claude, codex or pi")
    s.add_argument("--model", help="model for the agent (empty removes it)")
    s.add_argument(
        "--only-if-new",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="skip the agent when nothing new arrived since the last run",
    )
    s.add_argument("--off", action="store_true", help="remove the schedule and its job")
    s.add_argument("--no-install", action="store_true", help="save the schedule only")
    s = ss.add_parser("mode", help="suggest (nothing moves) or act")
    s.add_argument("mode", choices=config_mod.MODES)
    s = ss.add_parser("mcp", help="how to connect an agent to the server")
    s.add_argument("client", nargs="?")
    p.set_defaults(fn=cmd_setup)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="jarvis", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--version", action="version", version=f"jarvis {__version__}")
    parser.add_argument(
        "--skill", nargs="?", const="jarvis", metavar="NAME", help="print a skill and exit"
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="config file (default: $JARVIS_CONFIG or ~/.config/jarvis/config.toml)",
    )
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("serve", help="run the MCP server")
    p.add_argument("--http", action="store_true", help="streamable HTTP (not built yet)")
    p.set_defaults(fn=cmd_serve)
    p = sub.add_parser("providers", help="list and check providers")
    p.add_argument("--no-check", action="store_true", help="don't contact providers")
    p.set_defaults(fn=cmd_providers)
    p = sub.add_parser("connect", help="install skills into agents and register the server")
    p.add_argument("agents", nargs="*", help="claude, codex, pi (default: every one found)")
    p.add_argument("--all", action="store_true", help="every supported agent found")
    p.add_argument("--force", action="store_true", help="move a same-named foreign skill aside")
    p.set_defaults(fn=cmd_connect)
    p = sub.add_parser(
        "call",
        help="call one MCP tool by hand",
        description="Arguments: key=value, key=@file, key:=<json>, a JSON object, or - (stdin).",
    )
    p.add_argument("tool")
    p.add_argument("arguments", nargs="*", help="key=value, key=@file, key:=json, {...} or -")
    p.set_defaults(fn=cmd_call)
    p = sub.add_parser("run", help="one unattended run of a workflow (what its schedule calls)")
    p.add_argument("workflow")
    p.add_argument("--force", action="store_true", help="run even if nothing is new")
    p.add_argument("--dry-run", action="store_true", help="check and show the command only")
    p.set_defaults(fn=cmd_run)
    _setup_parser(sub)

    args = parser.parse_args(argv)
    if args.skill:
        try:
            sys.stdout.write(skills.get(args.skill))
        except KeyError as exc:
            print(str(exc).strip('"'), file=sys.stderr)
            return 2
        return 0
    if not args.command:
        parser.print_help()
        return 2
    try:
        return args.fn(args)
    except (config_mod.ConfigError, secrets.SecretError, setup_mod.SetupError) as exc:
        if args.command == "setup":
            _print({"ok": False, "error": str(exc)})
        else:
            print(exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
