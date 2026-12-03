"""Minimal MICP HTTP client. Standard library only.

Every public function returns a JSON string and never raises.
The server list is read from micp_config on each call, and the token of
every configured server is scrubbed from anything that is returned.
"""

import json
import re
import urllib.error
import urllib.request

try:
    from . import micp_config
except ImportError:  # imported outside the plugin package (tests)
    import micp_config

TIMEOUT = 15
METHOD_NAME = re.compile(r"[a-z0-9_]+(\.[a-z0-9_]+)+")
INTEGRATION_NAME = re.compile(r"[a-z0-9_]+")


def _scrub(text, tokens):
    text = str(text)
    for token in tokens:
        if token:
            text = text.replace(token, "***")
    return text


def _dump(obj, tokens):
    return _scrub(json.dumps(obj, ensure_ascii=False), tokens)


def _request(conn, method, path, body=None, timeout=TIMEOUT):
    """Return (status, raw_text). Raises urllib/OS errors to the caller."""
    data = None
    headers = {"Authorization": "Bearer " + conn["token"], "Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(conn["url"] + path, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read().decode("utf-8", "replace")


def _http_error(exc):
    error = "http_error"
    try:
        parsed = json.loads(exc.read().decode("utf-8", "replace"))
        if isinstance(parsed, dict) and parsed.get("error"):
            error = parsed["error"]
    except Exception:
        pass
    return {"ok": False, "error": error, "status": exc.code}


def _failure(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return _http_error(exc)
    if isinstance(exc, micp_config.ConfigError):
        return {"ok": False, "error": "invalid_config", "message": str(exc)}
    if isinstance(exc, (urllib.error.URLError, OSError)):
        reason = getattr(exc, "reason", exc)
        return {"ok": False, "error": "unreachable", "message": str(reason)}
    return {"ok": False, "error": "client_error", "message": str(exc)}


def _target(server):
    """Return (name, conn, error, tokens) for the requested server name."""
    cfg = micp_config.load()
    name, conn, error = micp_config.resolve(cfg, server)
    return name, conn, error, micp_config.tokens(cfg)


def _discover(conn, target, integration, tokens, timeout=TIMEOUT):
    path = "/v1/discovery/integrations"
    if integration is not None and integration != "":
        if not isinstance(integration, str) or not INTEGRATION_NAME.fullmatch(integration):
            return _dump({"ok": False, "error": "invalid_integration", "requested": integration}, tokens)
        path += "/" + integration
    if target == "text":
        _, text = _request(conn, "GET", path + "?target=text", timeout=timeout)
        return _scrub(text, tokens)
    _, text = _request(conn, "GET", path, timeout=timeout)
    return _dump(json.loads(text), tokens)


def discovery(target="json", integration=None, server=None):
    """GET /v1/discovery/integrations, or /v1/discovery/integrations/{integration}
    for one integration's methods, on the named server (default if omitted).
    An empty integration counts as absent. Returns the server's answer unchanged."""
    tokens = []
    try:
        _, conn, error, tokens = _target(server)
        if error:
            return _dump(error, tokens)
        return _discover(conn, target, integration, tokens)
    except Exception as exc:
        return _dump(_failure(exc), tokens)


def call(tool, input=None, server=None):
    """POST /v1/call/{tool} on the named server (default if omitted).
    Returns the server's envelope unchanged."""
    tokens = []
    try:
        _, conn, error, tokens = _target(server)
        if error:
            return _dump(error, tokens)
        if not isinstance(tool, str) or not METHOD_NAME.fullmatch(tool):
            return _dump({"ok": False, "error": "invalid_method_name", "requested": tool}, tokens)
        if input is None:
            input = {}
        if not isinstance(input, dict):
            return _dump({"ok": False, "error": "invalid_input", "message": "input must be an object"}, tokens)
        _, text = _request(conn, "POST", "/v1/call/" + tool, {"input": input})
        return _dump(json.loads(text), tokens)
    except Exception as exc:
        return _dump(_failure(exc), tokens)


def probe(url, token, timeout=TIMEOUT):
    """One first-level discovery against url and token.
    Returns (ok, short line). Never raises; the token is scrubbed."""
    conn = {"url": (url or "").rstrip("/"), "token": token}
    try:
        result = json.loads(_discover(conn, "json", None, [token], timeout))
    except Exception as exc:
        result = _failure(exc)
    if isinstance(result, dict) and isinstance(result.get("integrations"), list):
        integrations = result["integrations"]
        accounts = sum(len(i.get("accounts") or []) for i in integrations if isinstance(i, dict))
        return True, "%d integrations, %d accounts" % (len(integrations), accounts)
    reason = result.get("error", "unexpected_response") if isinstance(result, dict) else "unexpected_response"
    detail = result.get("message") or result.get("status") if isinstance(result, dict) else None
    return False, _scrub("failed: %s%s" % (reason, " (%s)" % detail if detail else ""), [token])


def summary(server=None):
    """Short status for /micp and `hermes micp status [name]`."""
    try:
        name, conn, error, tokens = _target(server)
    except micp_config.ConfigError as exc:
        return "MICP config error: %s" % exc
    if error:
        if error["error"] == "unknown_server":
            return _scrub("Unknown server: %s (available: %s)" % (
                error["requested"], ", ".join(error["available"]) or "none"), tokens)
        if error["error"] == "no_default_server":
            return "No default server. Available: %s" % ", ".join(error["available"])
        return micp_config.NOT_CONFIGURED
    ok, line = probe(conn["url"], conn["token"])
    lines = [
        "MICP server: %s" % name,
        "URL: %s" % conn["url"],
        "Discovery: %s" % line if ok else "Discovery %s" % line,
    ]
    return _scrub("\n".join(lines), tokens)
