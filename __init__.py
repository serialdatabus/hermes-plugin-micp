"""Hermes plugin: MICP discovery and call."""

import json

try:
    from . import client, schemas, setup_cli
except ImportError:  # loaded outside a package (pytest collecting the repo root)
    import client
    import schemas
    import setup_cli


def _discovery_handler(args, **kwargs):
    try:
        args = args or {}
        return client.discovery(args.get("target") or "json", args.get("integration"))
    except Exception as exc:
        return json.dumps({"ok": False, "error": "client_error", "message": type(exc).__name__})


def _call_handler(args, **kwargs):
    try:
        args = args or {}
        return client.call(args.get("tool"), args.get("input"))
    except Exception as exc:
        return json.dumps({"ok": False, "error": "client_error", "message": type(exc).__name__})


def _status_command(raw_args=""):
    try:
        return client.summary()
    except Exception as exc:
        return "MICP status failed: " + type(exc).__name__


def register(ctx):
    env = ["MICP_URL", "MICP_TOKEN"]
    ctx.register_tool(
        name="micp_discovery",
        toolset="micp",
        schema=schemas.MICP_DISCOVERY,
        handler=_discovery_handler,
        requires_env=env,
        description=schemas.MICP_DISCOVERY["description"],
    )
    ctx.register_tool(
        name="micp_call",
        toolset="micp",
        schema=schemas.MICP_CALL,
        handler=_call_handler,
        requires_env=env,
        description="Call one MICP method",
    )
    ctx.register_command("micp", _status_command, description="MICP status")
    ctx.register_cli_command(
        name="micp",
        help="MICP setup and status",
        setup_fn=setup_cli.setup_parser,
        handler_fn=setup_cli.handle,
    )
