import pytest

from conftest import BASE, make_config
from jarvis.categories import ProviderError
from jarvis.core import Jarvis


@pytest.fixture
def store(tmp_path):
    return Jarvis(make_config(tmp_path, BASE))._providers["store.local"]


def test_put_get(store):
    assert store.get("a/b") is None
    assert store.put("a/b", "hello")["changed"] is True
    assert store.get("a/b") == "hello"


def test_overwrite_keeps_history(store, tmp_path):
    store.put("k", "one")
    result = store.put("k", "two")
    assert store.get("k") == "two"
    kept = tmp_path / "store" / result["previous_version"]
    assert kept.read_text() == "one"


def test_unchanged_write_is_noop(store):
    store.put("k", "same")
    assert store.put("k", "same") == {"key": "k", "changed": False}


@pytest.mark.parametrize("key", ["../etc/passwd", "/abs", "a//b", "", ".hidden", "a/../b"])
def test_bad_keys(store, key):
    with pytest.raises(ProviderError):
        store.put(key, "x")


def test_search_skips_history(store):
    store.put("k", "find me")
    store.put("k", "find me again")
    keys = [m["key"] for m in store.search("find")]
    assert keys == ["k"]
