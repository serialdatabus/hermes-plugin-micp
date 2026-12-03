"""`hermes micp setup|servers|remove|status` and the /micp slash command."""

import getpass
import re
import urllib.parse

try:
    from . import client, micp_config
except ImportError:  # imported outside the plugin package (tests)
    import client
    import micp_config

QUICK_TIMEOUT = 5
USAGE = "Usage: /micp [status [name] | servers | remove <name>]"


def setup_parser(parser):
    sub = parser.add_subparsers(dest="micp_action")
    sub.add_parser("setup", help="Add or replace a named server in ~/.hermes/micp.json, after testing it")
    sub.add_parser("servers", help="List the servers, the default, and what each one's discovery returns")
    remove = sub.add_parser("remove", help="Remove a server from micp.json (the remote server is not touched)")
    remove.add_argument("micp_name", metavar="name")
    status = sub.add_parser("status", help="Show a server's URL and what discovery returns (default server if omitted)")
    status.add_argument("micp_name", metavar="name", nargs="?")


def default_name(url, cfg):
    """`default` for the first server, otherwise the URL's host as a valid name."""
    if not cfg["servers"]:
        return micp_config.ENV_NAME
    host = urllib.parse.urlsplit(url).hostname or ""
    return re.sub(r"[^a-z0-9_-]+", "-", host.lower()).strip("-")


def _ask(prompt, default=""):
    shown = " [%s]" % default if default else ""
    return input("%s%s: " % (prompt, shown)).strip() or default


def _yes(prompt):
    return input(prompt).strip().lower() in ("y", "yes")


def _setup():
    try:
        cfg = micp_config.load() if micp_config.exists() else micp_config.empty()
    except micp_config.ConfigError as exc:
        print("Cannot read the config: %s" % exc)
        return 1
    # The first setup offers MICP_URL / MICP_TOKEN from the environment, if set.
    legacy = None if cfg["servers"] else micp_config.from_env()["servers"].get(micp_config.ENV_NAME)

    url = _ask("URL", legacy["url"] if legacy else "").rstrip("/")
    if not url.startswith(("http://", "https://")):
        print("A URL starting with http:// or https:// is required.")
        return 1
    name = _ask("Name", default_name(url, cfg))
    if not micp_config.NAME.fullmatch(name):
        print("The name must match ^[a-z0-9_-]+$.")
        return 1
    previous = cfg["servers"].get(name)
    if previous and not _yes("overwrite %s? [y/N] " % name):
        print("Not saved.")
        return 1
    if not previous and legacy and legacy["url"] == url:
        previous = legacy

    token = getpass.getpass("Token (hidden): ").strip()
    if not token:
        if not previous:
            print("The token is required.")
            return 1
        token = previous["token"]
        print("Keeping the existing token.")

    print("Testing discovery...")
    ok, line = client.probe(url, token)
    print("Discovery: " + line if ok else "Discovery " + line)
    if not ok and not _yes("Save anyway? [y/N] "):
        print("Not saved.")
        return 1

    micp_config.add_server(cfg, name, url, token)
    micp_config.save(cfg)
    print("Saved %s to %s%s." % (name, micp_config.path(), " (default)" if cfg["default"] == name else ""))
    print("Restart Hermes so the tools list the new server.")
    return 0


def list_servers():
    cfg = micp_config.load()
    if not cfg["servers"]:
        return micp_config.NOT_CONFIGURED
    rows = []
    for name, server in sorted(cfg["servers"].items()):
        _, line = client.probe(server["url"], server["token"], timeout=QUICK_TIMEOUT)
        rows.append(("*" if name == cfg["default"] else " ", name, server["url"], line))
    width_name = max(len(r[1]) for r in rows)
    width_url = max(len(r[2]) for r in rows)
    lines = ["%s %-*s  %-*s  %s" % (mark, width_name, name, width_url, url, line) for mark, name, url, line in rows]
    lines.append("* default" + ("" if micp_config.exists() else "  (from MICP_URL and MICP_TOKEN)"))
    return client._scrub("\n".join(lines), micp_config.tokens(cfg))


def remove(name):
    """Remove one server from micp.json. Returns (exit code, message)."""
    if not micp_config.exists():
        if micp_config.from_env()["servers"]:
            return 1, "The only server comes from MICP_URL and MICP_TOKEN; there is no %s to edit." % micp_config.path()
        return 1, micp_config.NOT_CONFIGURED
    cfg = micp_config.load()
    if not micp_config.remove_server(cfg, name):
        return 1, "Unknown server: %s (available: %s)" % (name, ", ".join(sorted(cfg["servers"])) or "none")
    micp_config.save(cfg)
    lines = ["Removed %s from %s." % (name, micp_config.path())]
    if cfg["default"] is None:
        lines.append("No server left. Run: hermes micp setup." if not cfg["servers"] else "No default server.")
    else:
        lines.append("Default: %s." % cfg["default"])
    lines.append("Restart Hermes so the tools list the change.")
    return 0, "\n".join(lines)


def run(action, name=None):
    """The non-interactive actions, shared by the CLI and /micp. Returns (exit code, text)."""
    try:
        if action in (None, "", "status"):
            text = client.summary(name)
            return (0 if text.startswith("MICP server:") else 1), text
        if action == "servers":
            return 0, list_servers()
        if action == "remove":
            if not name:
                return 1, "Usage: remove <name>"
            return remove(name)
        if action == "setup":
            return 1, "Run `hermes micp setup` in a terminal: the token is asked with a hidden prompt."
        return 1, USAGE
    except micp_config.ConfigError as exc:
        return 1, "MICP config error: %s" % exc


def slash_command(raw_args=""):
    parts = (raw_args or "").split()
    return run(parts[0] if parts else None, parts[1] if len(parts) > 1 else None)[1]


def handle(args):
    action = getattr(args, "micp_action", None)
    try:
        if action == "setup":
            return _setup()
        code, text = run(action, getattr(args, "micp_name", None))
        print(text)
        return code
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.")
        return 1
