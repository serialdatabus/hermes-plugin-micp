"""Named MICP servers, stored in ~/.hermes/micp.json (HERMES_HOME if set), mode 0600.

    {"default": "prod", "servers": {"prod": {"url": "https://...", "token": "..."}}}

When the file does not exist, MICP_URL and MICP_TOKEN from the environment are
used as one server called "default". The file is never written in that case.
The name is local to this machine; the token is the identity on the server.
"""

import json
import os
import re
import tempfile

NAME = re.compile(r"[a-z0-9_-]+")
ENV_NAME = "default"
NOT_CONFIGURED = "No server configured. Run: hermes micp setup."


class ConfigError(ValueError):
    pass


def path():
    home = os.environ.get("HERMES_HOME") or os.path.join(os.path.expanduser("~"), ".hermes")
    return os.path.join(home, "micp.json")


def exists():
    return os.path.exists(path())


def empty():
    return {"default": None, "servers": {}}


def from_env():
    url = (os.environ.get("MICP_URL") or "").strip().rstrip("/")
    token = (os.environ.get("MICP_TOKEN") or "").strip()
    if url and token:
        return {"default": ENV_NAME, "servers": {ENV_NAME: {"url": url, "token": token}}}
    return empty()


def load():
    """Return {"default": name or None, "servers": {name: {"url", "token"}}}.
    Entries with a bad name, url or token are skipped. Raises ConfigError
    when the file exists but cannot be read as a JSON object."""
    file = path()
    if not os.path.exists(file):
        return from_env()
    try:
        with open(file, encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError) as exc:
        raise ConfigError("cannot read %s (%s)" % (file, type(exc).__name__))
    if not isinstance(raw, dict):
        raise ConfigError("%s is not a JSON object" % file)
    servers = {}
    entries = raw.get("servers")
    for name, entry in (entries.items() if isinstance(entries, dict) else []):
        if not (isinstance(name, str) and NAME.fullmatch(name) and isinstance(entry, dict)):
            continue
        url, token = entry.get("url"), entry.get("token")
        if not (isinstance(url, str) and isinstance(token, str)):
            continue
        url, token = url.strip().rstrip("/"), token.strip()
        if url and token:
            servers[name] = {"url": url, "token": token}
    default = raw.get("default")
    if not isinstance(default, str) or default not in servers:
        default = None
    return {"default": default, "servers": servers}


def save(cfg):
    """Write cfg to path() atomically, mode 0600."""
    file = path()
    directory = os.path.dirname(file)
    os.makedirs(directory, exist_ok=True)
    data = {
        "default": cfg["default"],
        "servers": {name: {"url": s["url"], "token": s["token"]} for name, s in sorted(cfg["servers"].items())},
    }
    fd, tmp = tempfile.mkstemp(prefix=".micp-", suffix=".json", dir=directory)  # created 0600
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, file)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def add_server(cfg, name, url, token):
    """Add or replace one server in cfg. The first server becomes the default."""
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise ConfigError("server name must match ^[a-z0-9_-]+$")
    url, token = (url or "").strip().rstrip("/"), (token or "").strip()
    if not url or not token:
        raise ConfigError("url and token are required")
    cfg["servers"][name] = {"url": url, "token": token}
    if cfg["default"] is None:
        cfg["default"] = name
    return cfg


def remove_server(cfg, name):
    """Remove one server from cfg. If it was the default, the default moves to
    the first remaining server, or None. Returns False if the name is unknown."""
    if name not in cfg["servers"]:
        return False
    del cfg["servers"][name]
    if cfg["default"] == name:
        remaining = sorted(cfg["servers"])
        cfg["default"] = remaining[0] if remaining else None
    return True


def resolve(cfg, requested=None):
    """Return (name, {"url", "token"}, None), or (None, None, error envelope).
    An empty name counts as absent and selects the default."""
    servers = cfg["servers"]
    if requested is None or requested == "":
        name = cfg["default"]
        if name is not None:
            return name, servers[name], None
        if not servers:
            return None, None, {"ok": False, "error": "not_configured", "message": NOT_CONFIGURED}
        return None, None, {"ok": False, "error": "no_default_server", "available": sorted(servers)}
    if not isinstance(requested, str) or requested not in servers:
        return None, None, {"ok": False, "error": "unknown_server", "requested": requested, "available": sorted(servers)}
    return requested, servers[requested], None


def tokens(cfg):
    """Every token that must never be shown: all servers, plus MICP_TOKEN."""
    found = [s["token"] for s in cfg["servers"].values()]
    env = (os.environ.get("MICP_TOKEN") or "").strip()
    if env:
        found.append(env)
    return found


def describe(cfg):
    """The sentence appended to both tool descriptions."""
    names = sorted(cfg["servers"])
    if not names:
        return NOT_CONFIGURED
    default = cfg["default"]
    return "Servers: %s (%s)." % (", ".join(names), "default: " + default if default else "no default, pass server")
