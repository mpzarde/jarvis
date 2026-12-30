"""Local images in a post: find them in the Markdown, make them safe to upload.

A post may point at pictures on this computer (`![A lake](/Users/me/lake.jpg)`).
`publish` uploads each one and puts its public link in the post. Before that,
`prepare` re-encodes the picture, so no metadata (GPS position, camera serial,
captions) leaves the computer and anything that isn't a picture is refused.
"""

from __future__ import annotations

import io
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import url2pathname

MAX_EDGE = 2560  # px; hosts scale down further for the page
MAX_PIXELS = 200_000_000  # above any camera's; refuses decompression bombs
JPEG_QUALITY = 90


class ImageError(Exception):
    """A picture that can't go in the post (shown to the agent)."""


@dataclass(frozen=True)
class Picture:
    """A picture ready to upload: re-encoded, without metadata."""

    filename: str
    content_type: str
    data: bytes


# Code comes first so that images shown as examples in it are left alone.
_TOKENS = re.compile(
    r"""
    (?P<fence>^[ ]{0,3}(?P<ticks>`{3,}|~{3,})[^\n]*\n(?:.*?^[ ]{0,3}(?P=ticks)[`~]*[ \t]*$|.*\Z))
  | (?P<code>(?<!`)(?P<tick>`+)(?!`).+?(?<!`)(?P=tick)(?!`))
  | (?P<open>!\[(?P<alt>(?:\\.|[^\]\\])*)\]\([ \t]*)
    (?:<(?P<angle>[^>\n]+)>|(?P<bare>(?:[^()\n]|\([^()\n]*\))+?))
    (?P<close>(?:[ \t]+(?:"[^"\n]*"|'[^'\n]*'))?[ \t]*\))
  | (?P<html><img\b[^>]*?\bsrc[ ]*=[ ]*(?P<quote>["']))(?P<src>[^"'>]+)(?P=quote)
    """,
    re.VERBOSE | re.MULTILINE | re.DOTALL,
)


def _target(m: re.Match[str]) -> str:
    return (m["angle"] or m["bare"] or m["src"] or "").strip()


def is_local(target: str) -> bool:
    """True for a file on this computer, false for a link (https:, data:, //host)."""
    if target.lower().startswith("file:"):
        return True
    # Two letters or more: C:\ is a Windows drive, not a scheme.
    return bool(target) and not re.match(r"[a-zA-Z][a-zA-Z0-9+.-]+:|//|#", target)


def local_images(body: str) -> dict[str, str]:
    """{target as written: alt text} for each local image, in order, once each."""
    found: dict[str, str] = {}
    for m in _TOKENS.finditer(body):
        target = _target(m)
        if is_local(target) and not found.get(target):
            found[target] = (m["alt"] or "").strip()
    return found


def replace(body: str, links: dict[str, str]) -> str:
    """The body with each local image's target replaced by its link."""

    def swap(m: re.Match[str]) -> str:
        link = links.get(_target(m))
        if link is None:
            return m[0]
        if m["src"]:
            return f"{m['html']}{link}{m['quote']}"
        return f"{m['open']}{link}{m['close']}"

    return _TOKENS.sub(swap, body)


def find_file(target: str, exists: Callable[[Path], bool] = Path.is_file) -> Path:
    """The file an image target names. Relative paths are refused: the server has no
    folder of its own to read them from."""
    if target.lower().startswith("file:"):
        candidates = [Path(url2pathname(urlsplit(target).path))]
    else:
        candidates = [Path(target).expanduser(), Path(unquote(target)).expanduser()]
    if not candidates[0].is_absolute():
        raise ImageError(f"image {target!r}: use the file's full path")
    for path in candidates:
        if exists(path):
            return path
    raise ImageError(f"image {target!r}: no such file")


def prepare(path: Path) -> Picture:
    """Re-encode a picture for the web: upright, at most MAX_EDGE px, no metadata.

    Photos (HEIC too) become JPEG; PNG and pictures with transparency become PNG.
    The file itself isn't touched.
    """
    import pillow_heif
    from PIL import Image, ImageOps

    pillow_heif.register_heif_opener()
    try:
        with Image.open(path) as source:
            if source.width * source.height > MAX_PIXELS:
                raise ImageError(f"image {path.name}: too large ({source.width}x{source.height})")
            if source.format != "MPO" and getattr(source, "n_frames", 1) > 1:
                raise ImageError(f"image {path.name}: animated pictures aren't supported")
            profile = source.info.get("icc_profile")
            as_png = source.format in ("PNG", "GIF") or source.has_transparency_data
            image = ImageOps.exif_transpose(source)
            if as_png:
                image = image.convert("RGBA" if image.has_transparency_data else "RGB")
            elif image.mode != "RGB":
                if image.mode != "L":
                    profile = None  # a CMYK profile doesn't describe the RGB copy
                image = image.convert("RGB")
            image.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
    except ImageError:
        raise
    except Exception as exc:  # Pillow raises many types for files it can't read
        raise ImageError(f"image {path.name}: not a picture Jarvis can read") from exc

    # Savers may copy what's in info (EXIF, XMP, comments): keep only the colours.
    image.info = {}
    out = io.BytesIO()
    if as_png:
        image.save(out, "PNG", optimize=True, icc_profile=profile)
        return Picture(f"{path.stem}.png", "image/png", out.getvalue())
    image.save(out, "JPEG", quality=JPEG_QUALITY, optimize=True, icc_profile=profile)
    return Picture(f"{path.stem}.jpg", "image/jpeg", out.getvalue())
