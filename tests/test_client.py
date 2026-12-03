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
