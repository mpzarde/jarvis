import pytest

from conftest import BASE, make_config
from jarvis.config import ConfigError, load


def test_loads_base(tmp_path):
    cfg = make_config(tmp_path, BASE)
    assert [p.full_name for p in cfg.providers] == ["publish.blog"]
    assert cfg.retired == []


@pytest.mark.parametrize(
    ("extra", "problem"),
    [
        ('\n[accounts.a]\npassword = "hunter2"\n', "must be a reference"),
        ('\n[publish.x]\ntype = "writeas"\ntoken = "abc"\n', "must be a reference"),
        ('\n[publish.x]\ntype = "writeas"\naccount = "missing"\n', "unknown account"),
        ('\n[publish.x]\nsite = "h"\n', "needs a 'type'"),
        ('\n[gadgets.x]\ntype = "y"\n', "unknown a category 'gadgets'"),
    ],
)
def test_problems_are_reported(tmp_path, extra, problem):
    with pytest.raises(ConfigError) as err:
        make_config(tmp_path, BASE + extra)
    assert any(problem in p for p in err.value.problems)


def test_unknown_setting(tmp_path):
    with pytest.raises(ConfigError, match="unknown a setting 'foo'"):
        make_config(tmp_path, "foo = 1\n" + BASE)


def test_older_config_loads_with_retired_entries_listed(tmp_path):
    old = (
        'mode = "act"\ngather_timeout = 30\n'
        + BASE
        + '\n[mail.gmail]\ntype = "imap"\npassword = "keychain:jarvis/mail.gmail"\n'
        + '\n[store.local]\ntype = "folder"\n'
        + '\n[deliver.morning]\nto = ["mail.gmail:me"]\n'
        + '\n[workflow.morning]\nsources = ["mail"]\n'
    )
    cfg = make_config(tmp_path, old)
    assert [p.full_name for p in cfg.providers] == ["publish.blog"]
    assert set(cfg.retired) == {
        "mode",
        "gather_timeout",
        "mail.gmail",
        "store.local",
        "deliver.morning",
        "workflow.morning",
    }


def test_account_options_are_shared(tmp_path):
    text = (
        BASE
        + '\n[accounts.w]\ncollection = "b"\ntoken = "env:TOKEN"\n'
        + '[publish.w]\ntype = "writeas"\naccount = "w"\n'
    )
    spec = next(p for p in make_config(tmp_path, text).providers if p.name == "w")
    assert spec.account == {"collection": "b", "token": "env:TOKEN"}


def test_example_config_is_valid(tmp_path):
    from importlib.resources import files

    path = tmp_path / "config.toml"
    path.write_text(files("jarvis").joinpath("config.example.toml").read_text())
    cfg = load(path)
    assert {"publish.blog"} <= {p.full_name for p in cfg.providers}
    assert cfg.retired == []
