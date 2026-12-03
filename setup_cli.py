"""`hermes micp setup` and `hermes micp status`."""

import getpass
import os

try:
    from . import client
except ImportError:  # imported outside the plugin package (tests)
    import client


def env_path():
    home = os.environ.get("HERMES_HOME") or os.path.join(os.path.expanduser("~"), ".hermes")
    return os.path.join(home, ".env")


def write_env(path, values):
    """Set KEY=value lines in path, replacing existing keys. File mode 0600."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    pending = dict(values)
    out = []
    for line in lines:
        key = line.split("=", 1)[0].strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        if key in values:
            if key in pending:
                out.append("%s=%s" % (key, pending.pop(key)))
            continue  # drop duplicates of a key we manage
        out.append(line)
    for key, value in pending.items():
        out.append("%s=%s" % (key, value))
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    os.chmod(path, 0o600)


def setup_parser(parser):
    sub = parser.add_subparsers(dest="micp_action")
    sub.add_parser("setup", help="Ask for MICP_URL and MICP_TOKEN, test them, save to ~/.hermes/.env")
    sub.add_parser("status", help="Show the configured URL and what discovery returns")


def _setup():
    current = (os.environ.get("MICP_URL") or "").rstrip("/")
    prompt = "MICP_URL%s: " % (" [%s]" % current if current else "")
    url = (input(prompt).strip() or current).rstrip("/")
    if not url:
        print("MICP_URL is required.")
        return 1
    token = getpass.getpass("MICP_TOKEN (hidden): ").strip()
    if not token:
        token = os.environ.get("MICP_TOKEN") or ""
        if not token:
            print("MICP_TOKEN is required.")
            return 1
        print("Keeping the existing token.")

    os.environ["MICP_URL"] = url
    os.environ["MICP_TOKEN"] = token
    print("Testing discovery...")
    status = client.summary()
    print(status)
    if "Discovery failed" in status:
        answer = input("Save anyway? [y/N] ").strip().lower()
        if answer not in ("y", "yes"):
            print("Not saved.")
            return 1

    path = env_path()
    write_env(path, {"MICP_URL": url, "MICP_TOKEN": token})
    print("Saved to %s" % path)
    return 0


def handle(args):
    action = getattr(args, "micp_action", None)
    try:
        if action == "setup":
            return _setup()
        print(client.summary())
        return 0
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.")
        return 1
