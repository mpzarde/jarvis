"""Collect a secret from the human, never through the agent.

- In a terminal: a hidden prompt.
- Otherwise (an agent is running the command): a one-time form on 127.0.0.1 in a
  background process. The agent shows the URL; the human pastes the secret into
  the browser; the agent waits with `jarvis setup secret <instance> --wait`.

Secrets go to the OS keyring. If the machine has no usable keyring, they go to
~/.config/jarvis/.env (mode 600) and the config reference becomes env:<NAME>.
"""

from __future__ import annotations

import html
import os
import secrets as pysecrets
import socket
import subprocess
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from . import secrets

FORM_TIMEOUT = 600  # seconds the form stays open


def keyring_usable() -> bool:
    try:
        import keyring

        keyring.get_password("jarvis", "__probe__")
    except Exception:
        return False
    backend = keyring.get_keyring()
    name = type(backend).__module__ + "." + type(backend).__name__
    no_backend = hasattr(backend, "backends") and not backend.backends
    return "fail" not in name and not no_backend


def env_ref(instance: str, field: str) -> str:
    name = f"JARVIS_{instance}_{field}".upper().replace(".", "_").replace("-", "_")
    return f"env:{name}"


def write_env(env_path: Path, name: str, value: str) -> None:
    if "\n" in value:
        raise secrets.SecretError("secret must be a single line")
    lines = env_path.read_text().splitlines() if env_path.exists() else []
    lines = [line for line in lines if not line.startswith(f"{name}=")] + [f"{name}={value}"]
    env_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(env_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    os.chmod(env_path, 0o600)
    os.environ[name] = value


def save(ref: str, value: str, env_path: Path) -> None:
    value = value.strip()
    if not value:
        raise secrets.SecretError("empty secret")
    if ref.startswith("keychain:"):
        secrets.store(ref, value)
    elif ref.startswith("env:"):
        write_env(env_path, ref.removeprefix("env:"), value)
    else:
        raise secrets.SecretError(f"bad reference {ref!r}")


def is_set(ref: str, env_path: Path) -> bool:
    secrets.load_dotenv(env_path)
    try:
        secrets.resolve(ref)
    except secrets.SecretError:
        return False
    return True


# ----- the one-time browser form ----------------------------------------------

PAGE = """<!doctype html><meta charset="utf-8"><title>Jarvis: {title}</title>
<style>body{{font:16px system-ui;max-width:34rem;margin:4rem auto;padding:0 1rem}}
input{{font:inherit;width:100%;padding:.5rem;margin:.5rem 0}}button{{font:inherit;padding:.5rem 1rem}}
.help{{color:#555}}</style>
<h1>{title}</h1><p class="help">{help}</p>
<form method="post"><input type="password" name="secret" autofocus autocomplete="off" required>
<button>Save to {where}</button></form>
<p class="help">It is stored on this machine only. The agent never sees it.</p>"""

DONE = """<!doctype html><meta charset="utf-8"><title>Jarvis</title>
<body style="font:16px system-ui;max-width:34rem;margin:4rem auto">
<h1>Saved</h1><p>You can close this tab and go back to your agent.</p>"""


def _linkify(text: str) -> str:
    out = []
    for word in html.escape(text).split(" "):
        if word.startswith("https://"):
            word = f'<a href="{word}" target="_blank" rel="noopener">{word}</a>'
        out.append(word)
    return " ".join(out)


def serve_form(ref: str, title: str, help_text: str, token: str, port: int, env_path: Path) -> None:
    where = "your keyring" if ref.startswith("keychain:") else str(env_path)

    class Handler(BaseHTTPRequestHandler):
        done = False

        def log_message(self, *args):  # keep the secret flow quiet
            pass

        def _send(self, code: int, body: str) -> None:
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path != f"/{token}":
                return self._send(404, "not found")
            page = PAGE.format(
                title=html.escape(title), help=_linkify(help_text), where=html.escape(where)
            )
            self._send(200, page)

        def do_POST(self):
            if self.path != f"/{token}":
                return self._send(404, "not found")
            length = min(int(self.headers.get("Content-Length", 0)), 8192)
            value = parse_qs(self.rfile.read(length).decode()).get("secret", [""])[0]
            try:
                save(ref, value, env_path)
            except secrets.SecretError as exc:
                return self._send(400, f"<p>{html.escape(str(exc))}</p>")
            Handler.done = True
            self._send(200, DONE)

    server = HTTPServer(("127.0.0.1", port), Handler)
    server.timeout = 1
    deadline = time.monotonic() + FORM_TIMEOUT
    while not Handler.done and time.monotonic() < deadline:
        server.handle_request()
    server.server_close()


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def start_form(ref: str, title: str, help_text: str, env_path: Path) -> dict:
    """Start the form in a background process and return its URL."""
    token = pysecrets.token_urlsafe(24)
    port = _free_port()
    env = {
        **os.environ,
        "JARVIS_FORM_REF": ref,
        "JARVIS_FORM_TITLE": title,
        "JARVIS_FORM_HELP": help_text,
        "JARVIS_FORM_TOKEN": token,
        "JARVIS_FORM_PORT": str(port),
        "JARVIS_FORM_ENV": str(env_path),
    }
    subprocess.Popen(
        [sys.executable, "-m", "jarvis.secret_entry"],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    url = f"http://127.0.0.1:{port}/{token}"
    for _ in range(50):  # wait until it is listening
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                break
        time.sleep(0.1)
    try:
        opened = webbrowser.open(url)
    except Exception:
        opened = False
    return {"url": url, "opened_browser": bool(opened), "expires_in_seconds": FORM_TIMEOUT}


def wait_for(ref: str, env_path: Path, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if is_set(ref, env_path):
            return True
        time.sleep(1)
    return is_set(ref, env_path)


if __name__ == "__main__":
    e = os.environ
    serve_form(
        e["JARVIS_FORM_REF"],
        e["JARVIS_FORM_TITLE"],
        e["JARVIS_FORM_HELP"],
        e["JARVIS_FORM_TOKEN"],
        int(e["JARVIS_FORM_PORT"]),
        Path(e["JARVIS_FORM_ENV"]),
    )
