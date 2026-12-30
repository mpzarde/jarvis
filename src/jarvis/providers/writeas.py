"""`writeas` publish provider: post to a blog on write.as or a WriteFreely server.

Config:
    [publish.blog]
    type = "writeas"
    site = "https://write.as"                  # default; or your WriteFreely server
    collection = "myblog"                      # the blog's alias
    blog_url = "https://blog.example.com"      # optional: a custom domain for post links
    token = "keychain:jarvis/publish.blog.token"

The token is an access token, got once with `jarvis setup login publish.blog`:
the user types their user name and password into a terminal prompt, Jarvis
trades them for a token and keeps only the token, in the keyring.

A post goes to the blog. A draft goes to the account's drafts, unlisted, where
the user can move it to the blog in write.as. Nothing is edited or deleted.
Pictures go to Snap.as, Write.as's photo host (part of Write.as Pro), with the same
token. A WriteFreely server has no photo host, so pictures are refused there.
API: https://developers.write.as/docs/api/ and https://developers.snap.as/docs/api/
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from .. import http
from ..categories import ProviderError, Publisher
from ..contract import Field, Preset
from ..images import Picture
from ..registry import provider_type

DEFAULT_SITE = "https://write.as"
SNAPAS_UPLOAD = "https://snap.as/api/photos/upload"


def post_url(site: str, blog_url: str | None, collection: str, data: dict[str, Any]) -> str:
    """The public link of a post the API just created."""
    if data.get("collection") is None and not data.get("slug"):  # a draft
        return f"{site}/{data['id']}"
    slug = data.get("slug") or data["id"]
    if blog_url:
        return f"{blog_url.rstrip('/')}/{slug}"
    return f"{site}/{collection}/{slug}"


@provider_type("writeas", categories={"publish"})
class WriteAs(Publisher):
    """A blog on write.as or a WriteFreely server."""

    fields = (
        Field("site", "write.as or your WriteFreely server", default=DEFAULT_SITE),
        Field(
            "collection",
            "The blog's alias, as in https://write.as/<alias>",
            required=True,
            example="myblog",
        ),
        Field(
            "blog_url",
            "Only if the blog has a custom domain: its address, for post links",
            example="https://blog.example.com",
        ),
        Field(
            "token",
            "An access token. Get one with `jarvis setup login <instance>` in a terminal.",
            kind="secret",
            required=True,
        ),
    )
    presets = (
        Preset(
            "write.as",
            "A blog on write.as",
            {"site": DEFAULT_SITE},
            secret_help=(
                "Don't paste a password here. In a terminal, run: jarvis setup login "
                "<instance>. It asks for your write.as user name and password, trades them "
                "for an access token and keeps only the token, in your keyring."
            ),
        ),
        Preset(
            "writefreely",
            "A blog on your own WriteFreely server",
            {"site": "https://writefreely.example.com"},
            secret_help="In a terminal, run: jarvis setup login <instance>.",
        ),
    )

    @property
    def site(self) -> str:
        return str(self.option("site") or DEFAULT_SITE).rstrip("/")

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Token {self.secret('token')}"}

    def _data(self, resp: http.Response, ok: tuple[int, ...] = (200, 201)) -> Any:
        if resp.status not in ok:
            raise ProviderError(f"{self.name}: {http.error_text(resp)}")
        body = resp.json() or {}
        return body.get("data", body) if isinstance(body, dict) else body

    def check(self) -> str:
        me = self._data(http.request("GET", f"{self.site}/api/me", headers=self._headers()))
        collection = self.require("collection")
        resp = http.request(
            "GET", f"{self.site}/api/collections/{quote(collection)}", headers=self._headers()
        )
        if resp.status == 404:
            raise ProviderError(f"{self.name}: no blog {collection!r} on {self.site}")
        self._data(resp)
        return f"ok ({me.get('username', '?')} on {self.site}, blog {collection})"

    def discover(self) -> dict[str, Any]:
        found = self._data(
            http.request("GET", f"{self.site}/api/me/collections", headers=self._headers())
        )
        aliases = [c.get("alias") for c in found or [] if c.get("alias")]
        result: dict[str, Any] = {"info": {"blogs": aliases}}
        if len(aliases) == 1 and not self.option("collection"):
            result["suggest"] = {"collection": aliases[0]}
        return result

    @classmethod
    def login_field(cls) -> str | None:
        return "token"

    def login(self, user: str, password: str) -> str:
        resp = http.request(
            "POST", f"{self.site}/api/auth/login", json_body={"alias": user, "pass": password}
        )
        data = self._data(resp)
        token = (data or {}).get("access_token")
        if not token:
            raise ProviderError(f"{self.name}: the login answered without a token")
        return token

    def check_images(self) -> None:
        # Also keeps another server's token from being sent to Snap.as.
        if self.site != DEFAULT_SITE:
            raise ProviderError(
                f"{self.name}: pictures can only be uploaded for write.as (to Snap.as), "
                f"not {self.site}; use links to pictures already online"
            )

    def upload_image(self, picture: Picture, alt: str) -> str:
        self.check_images()
        resp = http.request(
            "POST",
            SNAPAS_UPLOAD,
            headers={"Authorization": self.secret("token")},  # bare, unlike write.as
            form=(
                {"alt_text": alt} if alt else {},
                {"file": (picture.filename, picture.content_type, picture.data)},
            ),
        )
        if resp.status not in (200, 201):
            raise ProviderError(f"Snap.as, {picture.filename}: {http.error_text(resp)}")
        url = (self._data(resp) or {}).get("url")
        if not url:
            raise ProviderError(f"Snap.as, {picture.filename}: answered without a link")
        return url

    def publish(self, title: str, body: str, draft: bool) -> dict[str, Any]:
        collection = str(self.require("collection"))
        url = (
            f"{self.site}/api/posts"
            if draft
            else f"{self.site}/api/collections/{quote(collection)}/posts"
        )
        resp = http.request(
            "POST", url, headers=self._headers(), json_body={"title": title, "body": body}
        )
        data = self._data(resp)
        if draft:
            data = {**data, "collection": None, "slug": None}
        return {
            "id": data.get("id"),
            "url": post_url(self.site, self.option("blog_url"), collection, data),
            "draft": draft,
        }
