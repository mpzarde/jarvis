import io
import json
from pathlib import Path

import pytest
from PIL import Image
from test_writeas import API, CONFIG

from conftest import BASE, POSTED, make_config
from jarvis import core, images
from jarvis.core import Jarvis, JarvisError
from jarvis.providers.writeas import SNAPAS_UPLOAD

POSTS = ("POST", f"{API}/collections/mine/posts")
LINK = "https://i.snap.as/a1.jpg"


def photo(path: Path, fmt="JPEG", size=(40, 20), mode="RGB", **save) -> Path:
    exif = Image.Exif()
    exif[0x010F] = "SecretCam"
    exif[0x0112] = 6  # rotated a quarter turn
    exif.get_ifd(0x8825)[1] = "N"  # GPS
    Image.new(mode, size, "red").save(path, fmt, exif=exif, **save)
    return path


@pytest.fixture
def blog(tmp_path, monkeypatch, fake_http):
    monkeypatch.setenv("JARVIS_TEST_WRITEAS_TOKEN", "tok-1")
    fake_http.routes[("POST", SNAPAS_UPLOAD)] = (201, {"data": {"id": "a1", "url": LINK}})
    fake_http.routes[POSTS] = (201, {"data": {"id": "p", "slug": "s", "collection": {}}})
    return Jarvis(make_config(tmp_path, CONFIG))


def test_local_images_and_replace():
    body = """![One](/a/one.jpg) ![web](https://x.example/w.jpg) ![d](data:image/png;base64,xx)
![Two](</b/Mobile Documents/two (1).jpg> "Title") ![Three](/c/my three (2).png 'T')
<img alt="x" src="~/four.jpg" width=3> [a link](/not/an/image.jpg)
`![code](/no.jpg)`

```md
![fenced](/no.jpg)
```
![Again](/a/one.jpg) ![win](C:\\pics\\w.jpg)
"""
    found = images.local_images(body)
    assert found == {
        "/a/one.jpg": "One",
        "/b/Mobile Documents/two (1).jpg": "Two",
        "/c/my three (2).png": "Three",
        "~/four.jpg": "",
        "C:\\pics\\w.jpg": "win",
    }
    out = images.replace(body, {t: f"https://i/{n}" for n, t in enumerate(found)})
    assert "![One](https://i/0) ![web](https://x.example/w.jpg)" in out
    assert "![Two](https://i/1 \"Title\") ![Three](https://i/2 'T')" in out
    assert '<img alt="x" src="https://i/3" width=3> [a link](/not/an/image.jpg)' in out
    assert out.count("/no.jpg") == 2 and "![Again](https://i/0)" in out


def test_find_file(tmp_path):
    path = tmp_path / "a b.jpg"
    path.touch()
    for target in (str(path), str(path).replace(" ", "%20"), path.as_uri()):
        assert images.find_file(target) == path
    with pytest.raises(images.ImageError, match="full path"):
        images.find_file("a b.jpg")
    with pytest.raises(images.ImageError, match="no such file"):
        images.find_file(str(tmp_path / "nope.jpg"))


@pytest.mark.parametrize(
    ("fmt", "mode", "expect", "size"),
    [
        ("JPEG", "RGB", "JPEG", (200, 400)),
        ("PNG", "RGBA", "PNG", (200, 400)),
        ("WEBP", "RGB", "JPEG", (200, 400)),
        ("HEIF", "RGB", "JPEG", (400, 200)),  # pillow-heif drops the rotation when saving
    ],
)
def test_prepare_drops_metadata_and_keeps_it_upright(tmp_path, fmt, mode, expect, size):
    import pillow_heif

    pillow_heif.register_heif_opener()
    path = photo(tmp_path / "pic.x", fmt, size=(400, 200), mode=mode, xmp=b"<x>SecretPlace</x>")
    before = path.read_bytes()
    picture = images.prepare(path)
    out = Image.open(io.BytesIO(picture.data))
    assert out.format == expect and out.size == size
    assert not dict(out.getexif())
    assert b"Secret" not in picture.data and b"Exif" not in picture.data
    assert path.read_bytes() == before


def test_prepare_shrinks_and_refuses(tmp_path):
    big = photo(tmp_path / "big.jpg", size=(4000, 1000))
    assert max(Image.open(io.BytesIO(images.prepare(big).data)).size) == images.MAX_EDGE
    text = tmp_path / "secrets.jpg"
    text.write_text("not a picture")
    with pytest.raises(images.ImageError, match="not a picture"):
        images.prepare(text)
    frames = [Image.new("RGB", (5, 5), c) for c in ("red", "blue")]
    frames[0].save(tmp_path / "a.gif", save_all=True, append_images=frames[1:])
    with pytest.raises(images.ImageError, match="animated"):
        images.prepare(tmp_path / "a.gif")


def test_pictures_are_uploaded_and_linked(blog, fake_http, tmp_path):
    path = photo(tmp_path / "lake.jpg")
    r = blog.publish("publish.blog", "T", f"Look:\n\n![A lake é]({path})")
    assert r["images"] == [{"file": str(path), "url": LINK}]
    upload, post = fake_http.calls
    assert upload["headers"]["Authorization"] == "tok-1"
    assert upload["headers"]["Content-Type"].startswith("multipart/form-data; boundary=")
    assert 'name="alt_text"\r\n\r\nA lake é\r\n'.encode() in upload["data"]
    assert b'name="file"; filename="lake.jpg"\r\nContent-Type: image/jpeg' in upload["data"]
    assert b"SecretCam" not in upload["data"]
    assert post["json"]["body"] == f"Look:\n\n![A lake é]({LINK})\n"


def test_nothing_goes_out_if_a_picture_is_missing(blog, fake_http, tmp_path):
    good = photo(tmp_path / "good.jpg")
    with pytest.raises(JarvisError, match="no such file"):
        blog.publish("publish.blog", "T", f"![a]({good}) ![b]({tmp_path}/gone.jpg)")
    assert fake_http.calls == []


def test_failed_post_does_not_upload_again(blog, fake_http, tmp_path):
    body = f"![a]({photo(tmp_path / 'a.jpg')})"
    ok = fake_http.routes.pop(POSTS)
    with pytest.raises(JarvisError):
        blog.publish("publish.blog", "T", body)
    fake_http.routes[POSTS] = ok
    blog.publish("publish.blog", "T", body)
    assert [c["url"] for c in fake_http.calls].count(SNAPAS_UPLOAD) == 1
    log = (tmp_path / "state" / "uploads.jsonl").read_text().splitlines()
    assert len(log) == 1 and json.loads(log[0])["url"] == LINK


def test_failed_upload_posts_nothing(blog, fake_http, tmp_path):
    fake_http.routes[("POST", SNAPAS_UPLOAD)] = (403, {"error_msg": "Pro only"})
    with pytest.raises(JarvisError, match="a.jpg: HTTP 403: Pro only"):
        blog.publish("publish.blog", "T", f"![a]({photo(tmp_path / 'a.jpg')})")
    assert len(fake_http.calls) == 1


def test_slow_uploads_stop_before_posting(blog, fake_http, tmp_path, monkeypatch):
    monkeypatch.setattr(core, "UPLOAD_BUDGET", -10)
    with pytest.raises(JarvisError, match="uploaded 0 of 1 .* call publish again"):
        blog.publish("publish.blog", "T", f"![a]({photo(tmp_path / 'a.jpg')})")
    assert fake_http.calls == []


def test_writefreely_and_other_publishers_refuse_pictures(tmp_path, monkeypatch, fake_http):
    monkeypatch.setenv("JARVIS_TEST_WRITEAS_TOKEN", "tok-1")
    body = f"![a]({photo(tmp_path / 'a.jpg')})"
    own = CONFIG.replace('type = "writeas"', 'type = "writeas"\nsite = "https://wf.example"')
    with pytest.raises(JarvisError, match="only be uploaded for write.as"):
        Jarvis(make_config(tmp_path, own)).publish("publish.blog", "T", body)
    with pytest.raises(JarvisError, match="can't upload pictures"):
        Jarvis(make_config(tmp_path, BASE)).publish("publish.blog", "T", body)
    assert fake_http.calls == [] and POSTED == []
