# hermes-plugin-micp

<img src="profile.jpg" alt="Elizeu Carlos" width="120" align="right">

A Hermes Agent plugin that connects Hermes to an [MICP](https://micpprotocol.com) server.

MICP is a protocol for calling real integrations (Gmail, GitHub, Stripe) through a server that holds
the credentials. An agent asks what it can call, then calls it by name. It never sees a token, a host
or an endpoint. This plugin gives Hermes the two tools it needs to do that.

## Install

```bash
hermes plugins install serialdatabus/hermes-plugin-micp --enable
```

## Setup

```bash
hermes micp setup    # asks for MICP_URL and MICP_TOKEN, tests them, saves to ~/.hermes/.env
hermes micp status   # same as /micp in a session
```

## Tools

### `micp_discovery`

Lists what the credential can call, in two levels.

Without arguments, the integrations and how many methods each account has:

```json
{}
```

```json
{
  "micp": "0.3",
  "integrations": [
    { "integration": "gmail", "description": "Send and read mail through a Google account.",
      "accounts": [ { "account": "elizeu", "methods": 2 } ] }
  ]
}
```

With `integration`, the methods of that integration, with their input and output schemas:

```json
{ "integration": "gmail" }
```

```json
{
  "micp": "0.3",
  "integration": "gmail",
  "description": "Send and read mail through a Google account.",
  "accounts": [
    {
      "account": "elizeu",
      "methods": [
        { "name": "gmail.elizeu.send",
          "description": "Send a message from this account.",
          "input":  { "to":      { "type": "email", "required": true },
                      "subject": { "type": "text",  "required": true, "max": 200 },
                      "body":    { "type": "text",  "required": true } },
          "output": { "sent":       { "type": "boolean", "expected": true },
                      "message_id": { "type": "text" } } }
      ]
    }
  ]
}
```

`"target": "text"` returns the server's plain-text projection instead, at either level.
`integration` must match `^[a-z0-9_]+$`; otherwise the tool returns `invalid_integration`
without calling the server.

### `micp_call`

Calls one method by its `integration.account.method` name.

```json
{ "tool": "gmail.elizeu.send", "input": { "to": "a@b.pt", "subject": "Olá", "body": "Olá" } }
```

```json
{ "ok": true, "output": { "sent": true, "message_id": "18c2f..." } }
```

Errors come back as `{"ok": false, "error": ...}`: the server's error, `invalid_method_name`
(checked before any request), `unreachable` (network or 15 s timeout), with `status` on HTTP errors.

## The protocol

This plugin follows [MICP v0.3 draft](https://micpprotocol.com), the specification that lives in
[serialdatabus/micp-protocol](https://github.com/serialdatabus/micp-protocol):

- the paper: https://micpprotocol.com (nine sections, seven figures)
- the pack format, field by field: https://micpprotocol.com/pack-format
- the discovery endpoints: `spec/MICP-discovery.pdf` in the protocol repository
- the PDF: `spec/MICP-v0.2.pdf`

Two things to know before you point it at a server:

- the plugin speaks the **two-level** discovery (`/v1/discovery/integrations` and
  `/v1/discovery/integrations/{name}`). A server that still answers the older single endpoint
  will fail the second call, and the tool says so.
- it needs nothing else. No MCP, no OAuth, no SDK: one URL, one token, two tools.

## What it does not do

- It does not store secrets: the token stays in `MICP_TOKEN` and never appears in tool output.
- It does not talk to providers: every call goes to the MICP server, which holds the credentials.
- It does not create one tool per method: two tools, whatever the catalogue size.

## Author

<img src="profile.jpg" alt="Elizeu Carlos" width="160">

Elizeu Carlos, senior software engineer
- LinkedIn: https://www.linkedin.com/in/elizeu-carlos-618941121
- Email: elizeucarlos@gmail.com
- Site: https://elizeucarlos.dev

## License

Proprietary. All rights reserved. See [LICENSE](LICENSE).
