import pytest

from conftest import BASE, make_config
from jarvis.config import ConfigError


def test_loads_base(tmp_path):
    cfg = make_config(tmp_path, BASE)
    assert [p.full_name for p in cfg.providers] == ["mail.home", "calendar.personal", "store.local"]
    assert cfg.deliver["morning"].to == ["mail.home:me"]


@pytest.mark.parametrize(
    ("extra", "problem"),
    [
        ('\n[accounts.a]\npassword = "hunter2"\n', "must be a reference"),
        ('\n[mail.x]\ntype = "imap"\npassword = "hunter2"\n', "must be a reference"),
        ('\n[mail.x]\ntype = "imap"\naccount = "missing"\n', "unknown account"),
        ('\n[mail.x]\nhost = "h"\n', "needs a 'type'"),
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


def test_bad_mode(tmp_path):
    with pytest.raises(ConfigError, match="mode must be"):
        make_config(tmp_path, BASE.replace('"suggest"', '"yolo"'))


def test_deliver_must_name_known_provider(tmp_path):
    with pytest.raises(ConfigError, match="unknown provider"):
        make_config(tmp_path, BASE.replace('"mail.home:me"', '"mail.other:me"'))


def test_account_options_are_shared(tmp_path):
    text = (
        BASE
        + '\n[accounts.g]\nuser = "u@x"\npassword = "env:PW"\n[mail.g]\ntype = "imap"\naccount = "g"\n'
    )
    spec = next(p for p in make_config(tmp_path, text).providers if p.name == "g")
    assert spec.account == {"user": "u@x", "password": "env:PW"}


def test_example_config_is_valid(tmp_path):
    from importlib.resources import files

    path = tmp_path / "config.toml"
    path.write_text(files("jarvis").joinpath("config.example.toml").read_text())
    from jarvis.config import load

    cfg = load(path)
    assert {"mail.gmail", "mail.icloud", "store.local"} <= {p.full_name for p in cfg.providers}
