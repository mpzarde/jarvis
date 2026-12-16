import pytest

from conftest import make_config
from jarvis.categories import ProviderError
from jarvis.core import Jarvis
from jarvis.providers.writeas import post_url

CONFIG = """
state_dir = "{tmp}/state"

[publish.blog]
type = "writeas"
collection = "mine"
token = "env:JARVIS_TEST_WRITEAS_TOKEN"
"""
API = "https://write.as/api"


@pytest.fixture
def blog(tmp_path, monkeypatch, fake_http):
    monkeypatch.setenv("JARVIS_TEST_WRITEAS_TOKEN", "tok-1")
    return Jarvis(make_config(tmp_path, CONFIG))


def test_publish_to_the_blog(blog, fake_http):
    fake_http.routes[("POST", f"{API}/collections/mine/posts")] = (
        201,
        {
            "code": 201,
            "data": {"id": "abc", "slug": "hello-world", "collection": {"alias": "mine"}},
        },
    )
    r = blog.publish("publish.blog", "Hello world", "Body", draft=False)
    assert r["url"] == "https://write.as/mine/hello-world" and r["draft"] is False
    call = fake_http.calls[0]
    assert call["headers"]["Authorization"] == "Token tok-1"
    assert call["json"] == {"title": "Hello world", "body": "Body\n"}


def test_draft_goes_to_the_account_not_the_blog(blog, fake_http):
    fake_http.routes[("POST", f"{API}/posts")] = (201, {"code": 201, "data": {"id": "d1"}})
    r = blog.publish("publish.blog", "T", "B", draft=True)
    assert r == {
        "destination": "publish.blog",
        "id": "d1",
        "url": "https://write.as/d1",
        "draft": True,
    }


def test_api_error_is_shown(blog, fake_http):
    fake_http.routes[("POST", f"{API}/collections/mine/posts")] = (
        401,
        {"code": 401, "error_msg": "Invalid access token."},
    )
    with pytest.raises(Exception, match="HTTP 401: Invalid access token"):
        blog.publish("publish.blog", "T", "B")


def test_check_and_discover(blog, fake_http):
    fake_http.routes[("GET", f"{API}/me")] = (200, {"data": {"username": "me"}})
    fake_http.routes[("GET", f"{API}/collections/mine")] = (200, {"data": {"alias": "mine"}})
    fake_http.routes[("GET", f"{API}/me/collections")] = (200, {"data": [{"alias": "mine"}]})
    row = blog.providers(check=True)[0]
    assert row["status"] == "ok (me on https://write.as, blog mine)"
    assert blog.provider("publish.blog").discover() == {"info": {"blogs": ["mine"]}}


def test_check_unknown_blog(blog, fake_http):
    fake_http.routes[("GET", f"{API}/me")] = (200, {"data": {"username": "me"}})
    with pytest.raises(ProviderError, match="no blog 'mine'"):
        blog.provider("publish.blog").check()


def test_post_url_custom_domain_and_writefreely():
    data = {"id": "x", "slug": "s", "collection": {"alias": "b"}}
    assert (
        post_url("https://write.as", "https://blog.example/", "b", data) == "https://blog.example/s"
    )
    assert post_url("https://wf.example", None, "b", data) == "https://wf.example/b/s"
