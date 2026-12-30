"""A small JSON-over-HTTPS client on the standard library, shared by web providers.

Tests replace `transport` with a fake, so no provider test touches the network.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from . import __version__

USER_AGENT = f"jarvis/{__version__}"


@dataclass
class Response:
    status: int
    headers: dict[str, str]
    body: bytes

    def json(self) -> Any:
        return json.loads(self.body or b"null")


def _urllib(
    method: str, url: str, headers: dict[str, str], data: bytes | None, timeout: float
) -> Response:
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return Response(resp.status, dict(resp.headers), resp.read())
    except urllib.error.HTTPError as exc:
        return Response(exc.code, dict(exc.headers or {}), exc.read() or b"")


# (method, url, headers, data, timeout) -> Response
transport: Callable[[str, str, dict[str, str], bytes | None, float], Response] = _urllib


def request(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    json_body: Any = None,
    form: tuple[dict[str, str], dict[str, tuple[str, str, bytes]]] | None = None,
    timeout: float = 30,
) -> Response:
    """Send a request; the body, if any, is JSON or a multipart form
    (fields, {name: (filename, content type, data)}). Never raises on HTTP status."""
    all_headers = {"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})}
    data = None
    if json_body is not None:
        data = json.dumps(json_body).encode()
        all_headers["Content-Type"] = "application/json"
    elif form is not None:
        data, all_headers["Content-Type"] = multipart(*form)
    return transport(method, url, all_headers, data, timeout)


def multipart(
    fields: dict[str, str], files: dict[str, tuple[str, str, bytes]]
) -> tuple[bytes, str]:
    """Encode a multipart/form-data body. Returns (body, content type)."""
    boundary = uuid.uuid4().hex
    parts = []
    for name, value in fields.items():
        head = f'Content-Disposition: form-data; name="{name}"'
        parts.append(f"--{boundary}\r\n{head}\r\n\r\n{value}\r\n".encode())
    for name, (filename, content_type, content) in files.items():
        safe = filename.replace('"', "%22").replace("\r", " ").replace("\n", " ")
        head = (
            f'Content-Disposition: form-data; name="{name}"; filename="{safe}"\r\n'
            f"Content-Type: {content_type}"
        )
        parts.append(f"--{boundary}\r\n{head}\r\n\r\n".encode() + content + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def error_text(resp: Response) -> str:
    """A short reason from an error response, without echoing headers or secrets."""
    try:
        data = resp.json()
    except ValueError:
        data = None
    if isinstance(data, dict):
        for key in ("error", "message", "error_msg"):  # error_msg: write.as
            if data.get(key):
                return f"HTTP {resp.status}: {data[key]}"
    return f"HTTP {resp.status}"
