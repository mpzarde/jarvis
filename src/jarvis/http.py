"""A small JSON-over-HTTPS client on the standard library, shared by web providers.

Tests replace `transport` with a fake, so no provider test touches the network.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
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
    timeout: float = 30,
) -> Response:
    """Send a request; the body, if any, is JSON. Never raises on HTTP status."""
    all_headers = {"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})}
    data = None
    if json_body is not None:
        data = json.dumps(json_body).encode()
        all_headers["Content-Type"] = "application/json"
    return transport(method, url, all_headers, data, timeout)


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
