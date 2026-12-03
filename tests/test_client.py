import json
import os
import socket

import pytest

import client
import stub_server


@pytest.fixture
def server(monkeypatch):
    srv = stub_server.start()
    monkeypatch.setenv("MICP_URL", "http://127.0.0.1:%d//" % srv.server_address[1])
    monkeypatch.setenv("MICP_TOKEN", stub_server.TOKEN)
    yield srv
    srv.shutdown()
    srv.server_close()


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_discovery_returns_catalogue(server):
    assert json.loads(client.discovery()) == stub_server.CATALOGUE


def test_discovery_text(server):
    out = client.discovery("text")
    assert out == stub_server.CATALOGUE_TEXT
    assert server.requests[-1] == ("GET", "/v1/discovery/integrations?target=text")


def test_discovery_integration(server):
    assert json.loads(client.discovery(integration="gmail")) == stub_server.GMAIL
    assert stub_server.paths(server) == ["/v1/discovery/integrations/gmail"]


def test_discovery_invalid_integration_makes_no_request(server, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("HTTP request made")

    monkeypatch.setattr(client.urllib.request, "urlopen", boom)
    for bad in ["Gmail!", "Gmail", "gmail/x", "../admin", "gmail\n", " ", 7]:
        out = json.loads(client.discovery(integration=bad))
        assert out == {"ok": False, "error": "invalid_integration", "requested": bad}
    assert server.requests == []


def test_discovery_empty_integration_is_first_level(server):
    for empty in ["", None]:
        assert json.loads(client.discovery(integration=empty)) == stub_server.CATALOGUE
    assert stub_server.paths(server) == ["/v1/discovery/integrations"] * 2


def test_discovery_integration_text(server):
    out = client.discovery("text", integration="gmail")
    assert out == stub_server.GMAIL_TEXT
    assert stub_server.paths(server) == ["/v1/discovery/integrations/gmail?target=text"]


def test_call_ok(server):
    out = json.loads(client.call("clock.lisboa.now", {}))
    assert out["ok"] is True
    assert "time" in out["output"]
    assert server.requests[-1] == ("POST", "/v1/call/clock.lisboa.now")


def test_call_invalid_name_makes_no_request(server, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("HTTP request made")

    monkeypatch.setattr(client.urllib.request, "urlopen", boom)
    for bad in ["Gmail.send", "gmail", "gmail..send", "../admin", "", None, "gmail.elizeu.send/x"]:
        out = json.loads(client.call(bad, {}))
        assert out == {"ok": False, "error": "invalid_method_name", "requested": bad}
    assert server.requests == []


def test_call_name_with_trailing_newline_makes_no_request(server, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("HTTP request made")

    monkeypatch.setattr(client.urllib.request, "urlopen", boom)
    out = json.loads(client.call("gmail.elizeu.send\n", {}))
    assert out == {"ok": False, "error": "invalid_method_name", "requested": "gmail.elizeu.send\n"}
    assert server.requests == []


def test_http_error_envelope(server):
    out = json.loads(client.call("clock.lisboa.later", {}))
    assert out == {"ok": False, "error": "unknown_method", "status": 404}


def test_server_down_is_unreachable(monkeypatch):
    monkeypatch.setenv("MICP_URL", "http://127.0.0.1:%d" % _free_port())
    monkeypatch.setenv("MICP_TOKEN", stub_server.TOKEN)
    assert json.loads(client.discovery())["error"] == "unreachable"
    assert json.loads(client.call("clock.lisboa.now"))["error"] == "unreachable"
    assert "unreachable" in client.summary()


def test_token_never_in_output(server, monkeypatch):
    token = stub_server.TOKEN
    outputs = [
        client.discovery(),
        client.discovery("text"),
        client.discovery(integration="gmail"),
        client.discovery(integration=token),
        client.call("clock.lisboa.now", {"echo": token}),
        client.call("clock.lisboa.later", {}),
        client.call("bad name", {}),
        client.call(token, {}),
        client.summary(),
    ]
    monkeypatch.setenv("MICP_TOKEN", "wrong-" + token)
    outputs.append(client.discovery())
    outputs.append(client.call("clock.lisboa.now", {}))
    monkeypatch.setenv("MICP_URL", "http://127.0.0.1:%d" % _free_port())
    outputs.append(client.discovery())
    outputs.append(client.summary())
    for out in outputs:
        assert token not in out


# --- named servers -------------------------------------------------------

LAB_TOKEN = "lab-secret-token-2b8e1d"


def _boom(*a, **k):
    raise AssertionError("HTTP request made")


@pytest.fixture
def two_servers(hermes_home):
    """prod (default) and lab: two stubs on different ports, with different tokens."""
    prod = stub_server.start()
    lab = stub_server.start(LAB_TOKEN)
    cfg = {
        "default": "prod",
        "servers": {
            "prod": {"url": "http://127.0.0.1:%d/" % prod.server_address[1], "token": stub_server.TOKEN},
            "lab": {"url": "http://127.0.0.1:%d" % lab.server_address[1], "token": LAB_TOKEN},
        },
    }
    (hermes_home / "micp.json").write_text(json.dumps(cfg))
    yield prod, lab
    for srv in (prod, lab):
        srv.shutdown()
        srv.server_close()


def test_call_with_server_hits_that_server(two_servers):
    prod, lab = two_servers
    out = json.loads(client.call("clock.lisboa.now", {}, server="lab"))
    assert out["ok"] is True
    assert lab.requests == [("POST", "/v1/call/clock.lisboa.now")]
    assert prod.requests == []
    assert json.loads(client.discovery(server="lab")) == stub_server.CATALOGUE
    assert stub_server.paths(lab)[-1] == "/v1/discovery/integrations"
    assert prod.requests == []


def test_without_server_hits_default(two_servers):
    prod, lab = two_servers
    for server in (None, ""):
        assert json.loads(client.call("clock.lisboa.now", {}, server=server))["ok"] is True
        assert json.loads(client.discovery(server=server)) == stub_server.CATALOGUE
    assert stub_server.paths(prod) == ["/v1/call/clock.lisboa.now", "/v1/discovery/integrations"] * 2
    assert lab.requests == []


def test_unknown_server_makes_no_request(two_servers, monkeypatch):
    prod, lab = two_servers
    monkeypatch.setattr(client.urllib.request, "urlopen", _boom)
    for bad in ["lab2", "Lab", "prod ", 7]:
        expected = {"ok": False, "error": "unknown_server", "requested": bad, "available": ["lab", "prod"]}
        assert json.loads(client.call("clock.lisboa.now", {}, server=bad)) == expected
        assert json.loads(client.discovery(server=bad)) == expected
    assert prod.requests == [] and lab.requests == []


def test_not_configured_without_file_or_env(monkeypatch):
    monkeypatch.setattr(client.urllib.request, "urlopen", _boom)
    out = json.loads(client.call("clock.lisboa.now", {}))
    assert out["ok"] is False and out["error"] == "not_configured"
    out = json.loads(client.discovery(server="lab"))
    assert out == {"ok": False, "error": "unknown_server", "requested": "lab", "available": []}


def _load_plugin():
    import importlib.util

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = importlib.util.spec_from_file_location("micp_plugin", os.path.join(root, "__init__.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_no_token_in_any_tool_output(two_servers, hermes_home):
    plugin = _load_plugin()
    secrets = [stub_server.TOKEN, LAB_TOKEN]
    calls = []
    for server in [None, "prod", "lab", "lab2", LAB_TOKEN, stub_server.TOKEN]:
        calls += [
            (plugin._discovery_handler, {"server": server}),
            (plugin._discovery_handler, {"server": server, "target": "text"}),
            (plugin._discovery_handler, {"server": server, "integration": "gmail"}),
            (plugin._discovery_handler, {"server": server, "integration": LAB_TOKEN}),
            (plugin._call_handler, {"server": server, "tool": "clock.lisboa.now", "input": {"echo": LAB_TOKEN}}),
            (plugin._call_handler, {"server": server, "tool": "clock.lisboa.later"}),
            (plugin._call_handler, {"server": server, "tool": stub_server.TOKEN}),
            (plugin._call_handler, {"server": server, "tool": "clock.lisboa.now", "input": "x"}),
        ]
    outputs = [handler(args) for handler, args in calls]
    outputs += [plugin._status_command(""), plugin._status_command("status lab"),
                plugin._status_command("servers"), plugin._status_command("status " + LAB_TOKEN)]
    # a server that is down still answers without its token
    config = hermes_home / "micp.json"
    cfg = json.loads(config.read_text())
    cfg["servers"]["lab"]["url"] = "http://127.0.0.1:%d" % _free_port()
    config.write_text(json.dumps(cfg))
    outputs += [plugin._call_handler({"server": "lab", "tool": "clock.lisboa.now"}),
                plugin._discovery_handler({"server": "lab"}),
                plugin._status_command("servers")]
    assert any('"ok": true' in out for out in outputs)
    assert any("unreachable" in out for out in outputs)
    for out in outputs:
        for secret in secrets:
            assert secret not in out
