"""Hermes plugin: MICP discovery and call, on one or more named servers."""

import copy
import json

try:
    from . import client, micp_config, schemas, setup_cli
except ImportError:  # loaded outside a package (pytest collecting the repo root)
    import client
    import micp_config
    import schemas
    import setup_cli


def _discovery_handler(args, **kwargs):
    try:
        args = args or {}
        return client.discovery(args.get("target") or "json", args.get("integration"), args.get("server"))
    except Exception as exc:
        return json.dumps({"ok": False, "error": "client_error", "message": type(exc).__name__})


def _call_handler(args, **kwargs):
    try:
        args = args or {}
        return client.call(args.get("tool"), args.get("input"), args.get("server"))
    except Exception as exc:
        return json.dumps({"ok": False, "error": "client_error", "message": type(exc).__name__})


def _status_command(raw_args=""):
    try:
        return setup_cli.slash_command(raw_args)
    except Exception as exc:
        return "MICP command failed: " + type(exc).__name__


def servers_sentence():
    """What the model is told about the servers, read once at startup."""
    try:
        return micp_config.describe(micp_config.load())
    except Exception:
        return "The MICP config could not be read. Run: hermes micp servers."


def tool_schemas():
    """Both tool schemas, with the server list appended to each description."""
    sentence = servers_sentence()
    result = []
    for base in (schemas.MICP_DISCOVERY, schemas.MICP_CALL):
        schema = copy.deepcopy(base)
        schema["description"] = base["description"] + " " + sentence
        result.append(schema)
    return result


def register(ctx):
    discovery_schema, call_schema = tool_schemas()
    ctx.register_tool(
        name="micp_discovery",
        toolset="micp",
        schema=discovery_schema,
        handler=_discovery_handler,
        description=discovery_schema["description"],
    )
    ctx.register_tool(
        name="micp_call",
        toolset="micp",
        schema=call_schema,
        handler=_call_handler,
        description=call_schema["description"],
    )
    ctx.register_command(
        "micp", _status_command, description="MICP status, servers, remove", args_hint="[status [name] | servers | remove <name>]"
    )
    ctx.register_cli_command(
        name="micp",
        help="MICP servers: setup, servers, remove, status",
        setup_fn=setup_cli.setup_parser,
        handler_fn=setup_cli.handle,
    )
