# hermes-plugin-micp

A Hermes Agent plugin that connects Hermes to an [MICP](https://micpprotocol.com) server.

MICP is a protocol for calling real integrations (Gmail, GitHub, Stripe) through a server that holds
the credentials. An agent asks what it can call, then calls it by name. It never sees a token, a host
or an endpoint. This plugin gives Hermes the two tools it needs to do that.

## Install

```bash
hermes plugins install serialdatabus/hermes-plugin-micp --enable
hermes micp setup
```

## Setup

The plugin talks to one or more MICP servers, each under a name you choose. They live in
`~/.hermes/micp.json` (or `$HERMES_HOME/micp.json`), written with mode 0600:

```json
{
  "default": "prod",
  "servers": {
    "prod": { "url": "https://integracoes.exemplo.pt", "token": "..." },
    "lab":  { "url": "https://micp.labctl.xyz",        "token": "..." }
  }
}
```

```bash
hermes micp setup           # asks for URL, name and token (hidden), tests discovery, saves
hermes micp servers         # lists name, URL, the default (*) and each server's discovery result
hermes micp remove lab      # deletes the local entry; the remote server is not touched
hermes micp status [name]   # URL and discovery for the default, or for the named server
```

The same commands, except `setup`, work in a session as `/micp servers`, `/micp remove lab` and
`/micp status lab`. `/micp` alone is the status of the default server.

- `setup` suggests `default` as the name of the first server and the URL's host for the others.
  The first server becomes the default. Reusing a name asks `overwrite <name>? [y/N]`.
- `remove` on the default moves the default to another server, or to none if it was the last.
- Names match `^[a-z0-9_-]+$`. **The name is local**: it only exists in your `micp.json`, and the
  server never sees it. **The token is the identity**: it decides what the server lets you call.
  Two names with the same token are the same credential.
- Without `micp.json`, `MICP_URL` and `MICP_TOKEN` from the environment still work, as one server
  called `default`. The file is not written in that case; once it exists, it takes precedence.
- The tools learn the server names when Hermes starts, so restart Hermes after `setup` or `remove`.

## Tools

Both tools take an optional `server`, the name of a configured server. Without it they use the
default. Their descriptions end with the names the model can use, for example
`Servers: lab, prod (default: prod).`, or `No server configured. Run: hermes micp setup.`

```json
{ "server": "lab", "integration": "gmail" }
```

A name that is not configured is answered without any request:

```json
{ "ok": false, "error": "unknown_server", "requested": "lab2", "available": ["lab", "prod"] }
```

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

On another server:

```json
{ "server": "lab", "tool": "gmail.elizeu.send", "input": { "to": "a@b.pt", "subject": "Olá", "body": "Olá" } }
```

Errors come back as `{"ok": false, "error": ...}`: the server's error, `invalid_method_name` and
`unknown_server` (checked before any request), `not_configured` (no server at all), `unreachable`
(network or 15 s timeout), with `status` on HTTP errors.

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
- it needs nothing else. No MCP, no OAuth, no SDK: a URL and a token per server, two tools.

## What it does not do

- It does not show secrets: tokens stay in `micp.json` (mode 0600) or `MICP_TOKEN`, and no
  server's token appears in tool output.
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
