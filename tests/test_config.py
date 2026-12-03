import json
import os
import stat

import pytest

import micp_config
import setup_cli
import stub_server
from test_client import LAB_TOKEN, _free_port, _load_plugin


def _write(home, data):
    (home / "micp.json").write_text(json.dumps(data))


def _read(home):
    return json.loads((home / "micp.json").read_text())


def _mode(home):
    return stat.S_IMODE(os.stat(home / "micp.json").st_mode)


# --- read ----------------------------------------------------------------

def test_load_valid_file(hermes_home, monkeypatch):
    monkeypatch.setenv("MICP_URL", "https://env.example")  # the file wins over the environment
    monkeypatch.setenv("MICP_TOKEN", "env-token")
    _write(hermes_home, {
        "default": "prod",
        "servers": {
            "prod": {"url": "https://integracoes.exemplo.pt//", "token": " t-prod "},
            "lab": {"url": "https://micp.labctl.xyz", "token": "t-lab"},
            "Bad Name": {"url": "https://x", "token": "t"},
            "nourl": {"token": "t"},
            "notoken": {"url": "https://x"},
        },
    })
    assert micp_config.load() == {
        "default": "prod",
        "servers": {
            "prod": {"url": "https://integracoes.exemplo.pt", "token": "t-prod"},
            "lab": {"url": "https://micp.labctl.xyz", "token": "t-lab"},
        },
    }


def test_load_default_that_does_not_exist_is_none(hermes_home):
    _write(hermes_home, {"default": "gone", "servers": {"lab": {"url": "https://a", "token": "t"}}})
    assert micp_config.load()["default"] is None


def test_load_missing_file_with_env(hermes_home, monkeypatch):
    monkeypatch.setenv("MICP_URL", "https://micp.labctl.xyz///")
    monkeypatch.setenv("MICP_TOKEN", "env-token")
    assert micp_config.load() == {
        "default": "default",
        "servers": {"default": {"url": "https://micp.labctl.xyz", "token": "env-token"}},
    }
    assert not (hermes_home / "micp.json").exists()


def test_load_missing_file_without_env(hermes_home, monkeypatch):
    assert micp_config.load() == {"default": None, "servers": {}}
    monkeypatch.setenv("MICP_URL", "https://a")  # a URL without a token is not a server
    assert micp_config.load() == {"default": None, "servers": {}}
    assert not (hermes_home / "micp.json").exists()


def test_load_broken_file_raises(hermes_home):
    (hermes_home / "micp.json").write_text("{not json")
    with pytest.raises(micp_config.ConfigError):
        micp_config.load()


# --- write ---------------------------------------------------------------

def test_save_creates_0600_and_first_server_is_default(hermes_home):
    cfg = micp_config.load()
    micp_config.add_server(cfg, "lab", "https://micp.labctl.xyz//", "t-lab")
    micp_config.save(cfg)
    assert _mode(hermes_home) == 0o600
    assert _read(hermes_home) == {"default": "lab", "servers": {"lab": {"url": "https://micp.labctl.xyz", "token": "t-lab"}}}

    cfg = micp_config.load()
    micp_config.add_server(cfg, "prod", "https://integracoes.exemplo.pt", "t-prod")
    micp_config.save(cfg)
    assert _read(hermes_home)["default"] == "lab"
    assert _mode(hermes_home) == 0o600
    assert [f for f in os.listdir(hermes_home) if f != "micp.json"] == []  # no temp file left


def test_save_tightens_existing_permissions(hermes_home):
    _write(hermes_home, {"default": None, "servers": {}})
    os.chmod(hermes_home / "micp.json", 0o644)
    cfg = micp_config.load()
    micp_config.add_server(cfg, "lab", "https://a", "t")
    micp_config.save(cfg)
    assert _mode(hermes_home) == 0o600


def test_add_same_name_does_not_duplicate(hermes_home):
    cfg = micp_config.load()
    micp_config.add_server(cfg, "lab", "https://old", "t-old")
    micp_config.save(cfg)
    cfg = micp_config.load()
    micp_config.add_server(cfg, "lab", "https://new", "t-new")
    micp_config.save(cfg)
    text = (hermes_home / "micp.json").read_text()
    assert text.count('"lab"') == 2  # once as default, once as the key
    assert _read(hermes_home)["servers"] == {"lab": {"url": "https://new", "token": "t-new"}}


def test_add_rejects_bad_names():
    for bad in ["Lab", "lab.x", "", "lab ", "a/b", None]:
        with pytest.raises(micp_config.ConfigError):
            micp_config.add_server(micp_config.empty(), bad, "https://a", "t")


# --- remove --------------------------------------------------------------

def test_remove_default_moves_to_another(hermes_home):
    cfg = micp_config.empty()
    for name in ("prod", "lab", "staging"):
        micp_config.add_server(cfg, name, "https://" + name, "t-" + name)
    micp_config.save(cfg)
    code, text = setup_cli.remove("prod")
    assert code == 0 and "Default: lab." in text
    assert _read(hermes_home)["default"] == "lab"
    assert sorted(_read(hermes_home)["servers"]) == ["lab", "staging"]
    code, text = setup_cli.remove("staging")  # not the default: the default stays
    assert code == 0 and _read(hermes_home)["default"] == "lab"


def test_remove_last_leaves_empty_list(hermes_home):
    cfg = micp_config.add_server(micp_config.empty(), "lab", "https://a", "t")
    micp_config.save(cfg)
    code, text = setup_cli.remove("lab")
    assert code == 0
    assert _read(hermes_home) == {"default": None, "servers": {}}
    assert _mode(hermes_home) == 0o600
    assert micp_config.describe(micp_config.load()) == "No server configured. Run: hermes micp setup."
    code, text = setup_cli.remove("lab")
    assert code == 1 and "Unknown server: lab (available: none)" in text
    assert setup_cli.list_servers() == "No server configured. Run: hermes micp setup."


def test_remove_in_env_mode_writes_nothing(hermes_home, monkeypatch):
    monkeypatch.setenv("MICP_URL", "https://a")
    monkeypatch.setenv("MICP_TOKEN", "t")
    code, text = setup_cli.remove("default")
    assert code == 1 and "MICP_URL" in text
    assert not (hermes_home / "micp.json").exists()


# --- description ---------------------------------------------------------

class FakeCtx:
    def __init__(self):
        self.tools = {}
        self.commands = {}

    def register_tool(self, name, schema, description, **kwargs):
        self.tools[name] = (schema, description)

    def register_command(self, name, handler, **kwargs):
        self.commands[name] = handler

    def register_cli_command(self, **kwargs):
        pass


def test_description_lists_servers_and_default(hermes_home):
    _write(hermes_home, {"default": "prod", "servers": {
        "prod": {"url": "https://a", "token": "t-prod"},
        "lab": {"url": "https://b", "token": "t-lab"},
    }})
    ctx = FakeCtx()
    _load_plugin().register(ctx)
    assert sorted(ctx.tools) == ["micp_call", "micp_discovery"]
    for schema, description in ctx.tools.values():
        assert description.endswith("Servers: lab, prod (default: prod).")
        assert schema["description"] == description
        assert "server" in schema["parameters"]["properties"]
        assert "server" not in schema["parameters"]["required"]
        assert "t-prod" not in json.dumps(schema) and "t-lab" not in json.dumps(schema)


def test_description_without_servers():
    ctx = FakeCtx()
    _load_plugin().register(ctx)
    for _, description in ctx.tools.values():
        assert description.endswith("No server configured. Run: hermes micp setup.")


def test_description_with_env_server(monkeypatch):
    monkeypatch.setenv("MICP_URL", "https://a")
    monkeypatch.setenv("MICP_TOKEN", "t")
    ctx = FakeCtx()
    _load_plugin().register(ctx)
    for _, description in ctx.tools.values():
        assert description.endswith("Servers: default (default: default).")


# --- commands ------------------------------------------------------------

@pytest.fixture
def stub():
    srv = stub_server.start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _answers(monkeypatch, answers, token):
    replies = iter(answers)
    prompts = []

    def fake_input(prompt=""):
        prompts.append(prompt)
        return next(replies)

    monkeypatch.setattr("builtins.input", fake_input)
    monkeypatch.setattr(setup_cli.getpass, "getpass", lambda prompt="": token)
    return prompts


def test_setup_first_server_is_default(hermes_home, stub, monkeypatch, capsys):
    url = "http://127.0.0.1:%d/" % stub.server_address[1]
    prompts = _answers(monkeypatch, [url, ""], stub_server.TOKEN)  # name: accept the default
    assert setup_cli._setup() == 0
    assert prompts[1] == "Name [default]: "
    assert _read(hermes_home) == {"default": "default", "servers": {
        "default": {"url": url.rstrip("/"), "token": stub_server.TOKEN}}}
    assert _mode(hermes_home) == 0o600
    out = capsys.readouterr().out
    assert "2 integrations" in out and stub_server.TOKEN not in out


def test_setup_second_server_name_from_host_and_overwrite(hermes_home, stub, monkeypatch, capsys):
    micp_config.save(micp_config.add_server(micp_config.empty(), "prod", "https://a", "t-prod"))
    url = "http://127.0.0.1:%d" % stub.server_address[1]
    prompts = _answers(monkeypatch, [url, ""], stub_server.TOKEN)
    assert setup_cli._setup() == 0
    assert prompts[1] == "Name [127-0-0-1]: "
    assert _read(hermes_home)["default"] == "prod"
    assert sorted(_read(hermes_home)["servers"]) == ["127-0-0-1", "prod"]

    _answers(monkeypatch, [url, "prod", "n"], stub_server.TOKEN)  # declined: nothing changes
    assert setup_cli._setup() == 1
    assert _read(hermes_home)["servers"]["prod"] == {"url": "https://a", "token": "t-prod"}

    prompts = _answers(monkeypatch, [url, "prod", "y"], stub_server.TOKEN)
    assert setup_cli._setup() == 0
    assert "overwrite prod? [y/N] " in prompts
    assert _read(hermes_home)["servers"]["prod"] == {"url": url, "token": stub_server.TOKEN}
    assert len(_read(hermes_home)["servers"]) == 2


def test_servers_lists_and_tolerates_failures(hermes_home, stub):
    lab = stub_server.start(LAB_TOKEN)
    try:
        _write(hermes_home, {"default": "prod", "servers": {
            "prod": {"url": "http://127.0.0.1:%d" % stub.server_address[1], "token": stub_server.TOKEN},
            "lab": {"url": "http://127.0.0.1:%d" % lab.server_address[1], "token": "wrong"},
            "down": {"url": "http://127.0.0.1:%d" % _free_port(), "token": LAB_TOKEN},
        }})
        lines = setup_cli.list_servers().splitlines()
    finally:
        lab.shutdown()
        lab.server_close()
    assert lines[0].startswith("  down") and "failed: unreachable" in lines[0]
    assert lines[1].startswith("  lab") and "failed: unauthorized (401)" in lines[1]
    assert lines[2].startswith("* prod") and "2 integrations" in lines[2]
    assert lines[3] == "* default"


def test_status_for_named_server(hermes_home, stub):
    _write(hermes_home, {"default": "prod", "servers": {
        "prod": {"url": "http://127.0.0.1:%d" % _free_port(), "token": "t-prod"},
        "lab": {"url": "http://127.0.0.1:%d" % stub.server_address[1], "token": stub_server.TOKEN},
    }})
    assert "unreachable" in setup_cli.run("status")[1]
    code, text = setup_cli.run("status", "lab")
    assert code == 0 and "MICP server: lab" in text and "2 integrations" in text
    assert setup_cli.run("status", "nope")[0] == 1
    assert "Unknown server: nope (available: lab, prod)" in setup_cli.slash_command("status nope")
    assert "hermes micp setup" in setup_cli.slash_command("setup")
