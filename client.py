"""Minimal MICP HTTP client. Standard library only.

Every public function returns a JSON string and never raises.
The token is read from the environment on each call and is scrubbed
from anything that is returned.
"""

import json
import os
import re
import urllib.error
import urllib.request

TIMEOUT = 15
METHOD_NAME = re.compile(r"[a-z0-9_]+(\.[a-z0-9_]+)+")
INTEGRATION_NAME = re.compile(r"[a-z0-9_]+")


def _config():
    url = (os.environ.get("MICP_URL") or "").strip().rstrip("/")
    token = (os.environ.get("MICP_TOKEN") or "").strip()
    return url, token


def _scrub(text, token):
    text = str(text)
    if token:
        text = text.replace(token, "***")
    return text


def _dump(obj, token):
    return _scrub(json.dumps(obj, ensure_ascii=False), token)


def _request(method, path, body=None):
    """Return (status, raw_text). Raises urllib/OS errors to the caller."""
    url, token = _config()
    if not url:
        raise ValueError("MICP_URL is not set")
    if not token:
        raise ValueError("MICP_TOKEN is not set")
    data = None
    headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url + path, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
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
    if isinstance(exc, ValueError) and "is not set" in str(exc):
        return {"ok": False, "error": "not_configured", "message": str(exc)}
    if isinstance(exc, (urllib.error.URLError, OSError)):
        reason = getattr(exc, "reason", exc)
        return {"ok": False, "error": "unreachable", "message": str(reason)}
    return {"ok": False, "error": "client_error", "message": str(exc)}


def discovery(target="json", integration=None):
    """GET /v1/discovery/integrations, or /v1/discovery/integrations/{integration}
    for one integration's methods. An empty integration counts as absent.
    Returns the server's answer unchanged."""
    _, token = _config()
    try:
        path = "/v1/discovery/integrations"
        if integration is not None and integration != "":
            if not isinstance(integration, str) or not INTEGRATION_NAME.fullmatch(integration):
                return _dump({"ok": False, "error": "invalid_integration", "requested": integration}, token)
            path += "/" + integration
        if target == "text":
            _, text = _request("GET", path + "?target=text")
            return _scrub(text, token)
        _, text = _request("GET", path)
        return _dump(json.loads(text), token)
    except Exception as exc:
        return _dump(_failure(exc), token)


def call(tool, input=None):
    """POST /v1/call/{tool}. Returns the server's envelope unchanged."""
    _, token = _config()
    try:
        if not isinstance(tool, str) or not METHOD_NAME.fullmatch(tool):
            return _dump({"ok": False, "error": "invalid_method_name", "requested": tool}, token)
        if input is None:
            input = {}
        if not isinstance(input, dict):
            return _dump({"ok": False, "error": "invalid_input", "message": "input must be an object"}, token)
        _, text = _request("POST", "/v1/call/" + tool, {"input": input})
        return _dump(json.loads(text), token)
    except Exception as exc:
        return _dump(_failure(exc), token)


def summary():
    """Short status line for /micp and `hermes micp status`."""
    url, _ = _config()
    lines = ["MICP URL: " + (url or "(not set)")]
    result = json.loads(discovery())
    if isinstance(result, dict) and isinstance(result.get("integrations"), list):
        integrations = result["integrations"]
        accounts = sum(len(i.get("accounts") or []) for i in integrations if isinstance(i, dict))
        lines.append("Discovery: %d integrations, %d accounts" % (len(integrations), accounts))
    else:
        reason = result.get("error", "unexpected_response") if isinstance(result, dict) else "unexpected_response"
        detail = result.get("message") or result.get("status") if isinstance(result, dict) else None
        lines.append("Discovery failed: %s%s" % (reason, " (%s)" % detail if detail else ""))
    return "\n".join(lines)
