MICP_DISCOVERY = {
    "name": "micp_discovery",
    "description": (
        "List the integrations and accounts this credential can call. "
        "Call this before the first micp_call in a conversation."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "target": {
                "type": "string",
                "enum": ["json", "text"],
                "description": "Response format. Defaults to json.",
            },
        },
        "required": [],
    },
}

MICP_CALL = {
    "name": "micp_call",
    "description": (
        "Call one MICP method. The tool argument is integration.account.method, "
        "exactly as discovery returned it. Never invent a name."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "tool": {
                "type": "string",
                "description": "integration.account.method, e.g. gmail.elizeu.send",
            },
            "input": {
                "type": "object",
                "description": "Method input. Defaults to {}.",
            },
        },
        "required": ["tool"],
    },
}
