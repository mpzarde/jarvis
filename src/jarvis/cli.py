"""jarvis: set up and run the Jarvis MCP server. Claude Code uses the server's
tools through the Jarvis plugin; this command is for setup, checks and debugging.
Setup commands print JSON.

    jarvis setup                 create the config, then show what to do next
    jarvis connect [agent ...]   connect Jarvis to claude (all Claude apps) or pi (default: all found)
    jarvis setup <action> ...    configure Jarvis (status, types, add, login, secret, ...)
    jarvis serve                 run the MCP server on stdio (the plugin starts it)
    jarvis providers             check every destination (human-readable)
    jarvis call <tool> k=v ...   call one MCP tool by hand (k=@file, k:=json, or -)
    jarvis kb import scan <src>  scan a notes vault to import (then: copy <src> <vault> <folder>...)
    jarvis package [--out DIR]   zip the plugin to upload to claude.ai (Customize > Plugins)
    jarvis --skill [name]        print a skill (default: jarvis, the setup skill)
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import os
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


PLUGIN_HINT = (
    "Connect your agents: jarvis connect   (Claude Code, the Claude desktop app, pi)\n"
    "In Claude Code the plugin is best: /plugin marketplace add mpzarde/jarvis, "
    "then /plugin install jarvis@jarvis"
)


# ----- commands ------------------------------------------------------------------


def cmd_serve(args) -> int:
    from .server import build

    # A new machine has no config yet: start one (as `jarvis setup init` would), so
    # the server comes up and the configure skill can fill it in by asking.
    setup_mod.init(_path(args))
    build(_jarvis(args)).run("stdio")
    return 0


def cmd_kb(args) -> int:
    """Run the bundled kb-import.sh on the configured kb folder; its output as is."""
    import subprocess

    from . import settings as settings_mod

    script = settings_mod.kb_tooling() / "bin" / "kb-import.sh"
    if sys.platform == "win32":
        print("kb-import.sh needs bash: run it in WSL or Git Bash", file=sys.stderr)
        return 2
    root = settings_mod.current(_path(args))["kb"]["root"]["path"]
    env = {**os.environ, "KB_ROOT": root}
    return subprocess.run(["bash", str(script), *args.args], env=env, check=False).returncode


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


def cmd_first_run(args) -> int:
    """`jarvis setup`: config, connect every agent found, check the rest."""
    from . import agents, doctor

    path = _path(args)
    result = setup_mod.init(path)
    state = "created" if result["created"] else "found"
    print(f"Config: {result['config']} ({state})\n")
    names = [agent.name for agent in agents.detect()]
    for name in names:
        _print_connect(agents.connect(name))
    _offer_upload(names)
    print()
    print(doctor.summary(doctor.run(path)))
    print(
        '\nRestart your agents, then ask one to "configure Jarvis": it asks where your '
        "knowledge base and documents live and which blog to use, and fixes the rest."
    )
    return 0


def cmd_doctor(args) -> int:
    from . import doctor

    path = _path(args)
    if args.fix:
        result = doctor.fix(path, run_commands=sys.stdin.isatty())
        for item in result["fixed"]:
            print(f"fixed  {item['check']}: {'ok' if item['ok'] else 'FAILED'}")
    checks = doctor.run(path)
    print(doctor.summary(checks))
    return 0 if all(c["ok"] for c in checks) else 1


def _print_connect(result: dict) -> None:
    mark = "ok" if result.get("ok") else "FAILED"
    print(f"{result.get('label', result['agent'])}: {mark}")
    if result.get("error"):
        print(f"  {result['error']}")
    mcp = result.get("mcp")
    if mcp:
        print(f"  server: {mcp.get('status') or mcp.get('error')}")
    linked = [sk for sk in result.get("skills", []) if sk.get("ok")]
    if linked:
        print(f"  skills linked: {', '.join(sk['skill'] for sk in linked)}")
    for sk in result.get("skills", []):
        if not sk.get("ok"):
            print(f"  skill {sk['skill']}: {sk.get('error')}")
    for key in ("note", "tell_user"):
        if result.get(key):
            print(f"  {result[key]}")


def _offer_upload(names: list[str]) -> None:
    """After connecting a Claude agent: the zip to upload, the user's choice."""
    from . import agents, package

    if not any(n in agents.CLAUDE_FAMILY for n in names):
        return
    offer = package.offer()
    print(f"Plugin zip: {offer['zip'] if offer['ok'] else offer['error']}")
    if offer["ok"]:
        print(f"  {offer['tell_user']}")


def cmd_connect(args) -> int:
    from . import agents

    names = agents.expand(args.agents) if args.agents else [a.name for a in agents.detect()]
    if not names:
        print(
            "No supported agents found (Claude Code, the Claude desktop app, pi).", file=sys.stderr
        )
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
    _offer_upload(names)
    if ok:
        print("Restart each agent to see Jarvis's tools.")
    return 0 if ok else 1


def cmd_login(args) -> int:
    """Only in a terminal, so the password never passes through an agent."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        _print(
            {
                "ok": False,
                "error": "login needs a terminal: ask the user to run "
                f"'jarvis setup login {args.instance}' themselves",
            }
        )
        return 2
    user = input("User name: ").strip()
    password = getpass.getpass("Password (used once, never stored): ")
    _print(setup_mod.login(_path(args), args.instance, user, password))
    return 0


def cmd_package(args) -> int:
    from . import package

    try:
        target = package.build((args.out or package.default_out_dir()).expanduser())
    except package.PackageError as exc:
        print(exc, file=sys.stderr)
        return 2
    print(target)
    print("Upload it at claude.ai: Customize > Plugins > Add > Upload plugin.")
    return 0


def cmd_setup(args) -> int:
    path = _path(args)
    action = args.action
    if action is None:
        return cmd_first_run(args)
    if action == "login":
        return cmd_login(args)
    if action == "doctor":
        return cmd_doctor(args)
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
    elif action == "kb":
        from . import settings as settings_mod

        result = settings_mod.create_kb_vault(path, args.vault)
    elif action == "discover":
        result = setup_mod.discover(path, args.instance, args.apply)
    else:  # "check"; argparse rejects anything else
        result = setup_mod.check(path, args.instance)
    _print(result)
    return 1 if result.get("ok") is False else 0


# ----- parser ----------------------------------------------------------------------


def _setup_parser(sub) -> None:
    p = sub.add_parser("setup", help="first run with no action; otherwise configure (JSON output)")
    ss = p.add_subparsers(dest="action")

    s = ss.add_parser("status", help="what is configured and what to do next")
    s.add_argument("--check", action="store_true", help="also contact every destination")
    s = ss.add_parser("types", help="provider types and their setup contracts")
    s.add_argument("category", nargs="?")
    s = ss.add_parser("init", help="create an empty config")
    s.add_argument("--timezone")

    s = ss.add_parser("add", help="add a provider instance, e.g. publish.blog")
    s.add_argument("instance")
    s.add_argument("--type", required=True)
    s.add_argument("--preset")
    s.add_argument("--set", action="append", metavar="KEY=VALUE", help="option; repeatable")
    s = ss.add_parser("set", help="change options of an instance")
    s.add_argument("instance")
    s.add_argument("pairs", nargs="+", metavar="KEY=VALUE", help="empty value removes the option")
    for name in ("enable", "disable"):
        s = ss.add_parser(name, help=f"{name} an instance")
        s.add_argument("instance")
    s = ss.add_parser("remove", help="remove an instance, or a retired section or setting")
    s.add_argument("instance")

    s = ss.add_parser("login", help="in a terminal: trade a user name and password for a token")
    s.add_argument("instance")
    s = ss.add_parser("secret", help="let the user enter an instance's secret")
    s.add_argument("instance")
    s.add_argument("--field", help="secret field (default: the first)")
    s.add_argument("--wait", action="store_true", help="wait until the secret is stored")
    s.add_argument("--timeout", type=float, default=600)
    s = ss.add_parser("discover", help="probe an instance and suggest options")
    s.add_argument("instance")
    s.add_argument("--apply", action="store_true", help="write the suggestions")
    s = ss.add_parser("kb", help="create the knowledge-base vault, or add what it's missing")
    s.add_argument("vault", nargs="?", help="vault name (default: the configured one)")
    s = ss.add_parser("doctor", help="check everything Jarvis needs here; --fix repairs it")
    s.add_argument("--fix", action="store_true", help="fix what can be fixed (and install tools)")
    s = ss.add_parser("check", help="contact destinations")
    s.add_argument("instance", nargs="?")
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

    p = sub.add_parser("serve", help="run the MCP server on stdio")
    p.set_defaults(fn=cmd_serve)
    p = sub.add_parser("providers", help="list and check destinations")
    p.add_argument("--no-check", action="store_true", help="don't contact them")
    p.set_defaults(fn=cmd_providers)
    p = sub.add_parser(
        "connect", help="connect Jarvis to Claude Code, the Claude desktop app or pi"
    )
    p.add_argument(
        "agents", nargs="*", help="claude, claude-desktop, pi (default: every one found)"
    )
    p.add_argument("--force", action="store_true", help="move a same-named foreign entry aside")
    p.set_defaults(fn=cmd_connect)
    p = sub.add_parser(
        "call",
        help="call one MCP tool by hand",
        description="Arguments: key=value, key=@file, key:=<json>, a JSON object, or - (stdin).",
    )
    p.add_argument("tool")
    p.add_argument("arguments", nargs="*", help="key=value, key=@file, key:=json, {...} or -")
    p.set_defaults(fn=cmd_call)
    p = sub.add_parser("kb", help="knowledge-base tools")
    kb = p.add_subparsers(dest="kb_command", required=True)
    k = kb.add_parser(
        "import",
        help="scan a notes vault, or copy its folders into a kb vault (kb-import.sh)",
        description="jarvis kb import scan <src> | copy <src> <vault> <folder>...",
    )
    k.add_argument("args", nargs=argparse.REMAINDER, help="scan <src> | copy <src> <vault> <folder>...")
    k.set_defaults(fn=cmd_kb)
    p = sub.add_parser("package", help="zip the plugin to upload to claude.ai")
    p.add_argument("--out", type=Path, help="folder for the zip (default: dist/ in the checkout)")
    p.set_defaults(fn=cmd_package)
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
