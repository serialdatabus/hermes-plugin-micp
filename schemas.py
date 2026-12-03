SERVER = {
    "type": "string",
    "description": "Server name, one of those listed in the tool description. Omit to use the default.",
}

MICP_DISCOVERY = {
    "name": "micp_discovery",
    "description": (
        "List what this credential can call. Without arguments it lists the integrations "
        "and how many methods each account has. With integration='name' it returns the "
        "methods of that integration, with their input and output schemas. "
        "Call it before micp_call, and never invent a method name."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "server": SERVER,
            "integration": {
                "type": "string",
                "description": "Integration name from the first level, e.g. gmail. Omit to list integrations.",
            },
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
            "server": SERVER,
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
