# Connecting an agent to cardinal

Cardinal's lessons are written by agents, through [MCP](https://modelcontextprotocol.io) tools: there is no model inside the app. An agent connected to cardinal can read a course, add and fix cards, publish them, see what the learner got wrong and, when no library widget fits, add a one-off widget. A fix made in one call is what the learner sees the next time they open the card.

This page says how to connect Claude (claude.ai, Claude Code, Claude Desktop) and any other MCP client. Setting up the server itself, and choosing how it is protected, is in [deploy.md](deploy.md).

## What the agent gets

One server, `cardinal`, with the tools below, an authoring guide and a short set of instructions that the client shows the model on connect.

| Tools | For |
| --- | --- |
| `list_courses`, `get_course` | find a course and see its lessons, settings and notation |
| `put_course`, `ingest_files` | set a course up and register its source files (where each one is and its hash, never the file) |
| `put_course_map`, `get_course_map`, `get_gaps` | record what each lecture covered, see what matters most and what has no cards yet, and list the material that is missing |
| `put_notation` | keep the course's notation sheet and the learner's own default notation |
| `put_lesson`, `create_cards`, `move_card`, `delete_card` | write the content (new cards are always drafts) |
| `get_card`, `update_card`, `get_card_history`, `rollback_card` | read, fix and undo, on a card's stable id |
| `validate`, `publish` | check cards and make the valid ones live (the rest come back with their errors) |
| `get_progress`, `get_mistakes`, `start_review` | what the learner has done, what to teach again, a set of cards for a voice or chat review |
| `list_widgets`, `add_widget`, `update_widget`, `get_widget`, `rollback_widget`, `verify_widget` | the widget library and a course's own widgets |
| `export_now` | write every lesson out as JSON now (see [Exporting lessons](deploy.md#exporting-lessons)) |

The guide that tells an agent how to write good cards (the rules validation enforces and the conventions it cannot check) is served as the MCP prompt `authoring-guide` and the resource `cardinal://guide/authoring`. An agent should read it before it writes anything.

## Two ways to connect

| | Over HTTP | Over stdio |
| --- | --- | --- |
| How | the client connects to `https://<your host>/mcp` | the client starts `cardinal mcp` and talks to it on stdin and stdout |
| Needs | a running `cardinal serve`, and a client that can reach it | `cardinal` installed on the computer that runs the client |
| Access | the same as the rest of the service: the [token](deploy.md#mode-2-bearer-token) or the [trusted proxy](deploy.md#mode-3-trusted-proxy-cloudflare-tunnel-and-access) | `--remote` sends the credentials below; without it there is nothing to protect |
| Clients | claude.ai, Claude Code, any client that speaks Streamable HTTP | Claude Code, Claude Desktop, any client that starts a command |

`cardinal mcp` has two forms:

- **`cardinal mcp --remote https://<your host>`** relays the client's requests to the cardinal server at that address, which holds the database, the tools and the access check. This is how a laptop agent works on a home server. Give it its credentials in the environment of the process: `CARDINAL_TOKEN` for a server in token mode, or `CARDINAL_ACCESS_CLIENT_ID` and `CARDINAL_ACCESS_CLIENT_SECRET` (an access proxy's service token) for a server behind one. The address may include `/mcp` or not.
- **`cardinal mcp`** on its own opens a local database (`--data-dir`, `CARDINAL_DATA_DIR`) and serves the tools from it: for an agent working on the same computer as the data. Keep to one cardinal process per data directory: do not point it at a directory a running `cardinal serve` uses (use `--remote`, or the HTTP endpoint, instead).

Both write only protocol messages to stdout; messages for you go to stderr.

Every revision an agent makes records which client made it ("claude-code via stdio", "claude-ai via http"), so `get_card_history` says who changed a card.

## Credentials

- **Token mode.** `Authorization: Bearer <CARDINAL_TOKEN>`. Make the token long and random (see deploy.md); anyone who has it can write your lessons, so treat it like a password.
- **Trusted proxy (Cloudflare Access).** Create a *service token* in Zero Trust and give it a *Service Auth* policy on the application. A client then sends the two headers `CF-Access-Client-Id: <id>` and `CF-Access-Client-Secret: <secret>`; Access checks them and attaches the signed assertion that cardinal verifies. `cardinal mcp --remote` sends both headers from `CARDINAL_ACCESS_CLIENT_ID` and `CARDINAL_ACCESS_CLIENT_SECRET`.
- **Loopback, no access mode.** An agent on the same computer reaches `http://localhost:8765/mcp` with no credentials. Only loopback names are accepted for the `Host` header in this mode, which keeps a web page from reaching it through a hostname that points at your computer.

**Keep credentials out of anything you commit.** Put them in the client's own settings (the default scope of `claude mcp add` is private to you) or in an environment variable, never in a repository's `.mcp.json`.

## Claude Code

Over HTTP, to a server in token mode:

```bash
claude mcp add --transport http cardinal https://<your host>/mcp --header "Authorization: Bearer <your token>"
```

Behind Cloudflare Access with a service token:

```bash
claude mcp add --transport http cardinal https://<your host>/mcp --header "CF-Access-Client-Id: <id>" --header "CF-Access-Client-Secret: <secret>"
```

On the same computer as `cardinal serve` with no access mode, leave the header out and use `http://localhost:8765/mcp`.

Or over stdio, relaying to the server (token mode shown; use the two service-token variables instead behind an access proxy):

```bash
claude mcp add cardinal --env CARDINAL_TOKEN=<your token> -- cardinal mcp --remote https://<your host>
```

Or over stdio on a local database:

```bash
claude mcp add cardinal -- cardinal mcp --data-dir <a folder for the database>
```

`claude mcp list` runs a health check and shows `Connected` once the server answers. If `cardinal` is not on the `PATH` that Claude Code starts commands with, give the command's absolute path.

## Claude Desktop

Claude Desktop starts a local server from its configuration file: open *Settings*, *Developer*, *Edit Config*, and add a server to `mcpServers` in `claude_desktop_config.json`, then restart Claude Desktop. To use a cardinal server, relay to it:

```json
{
  "mcpServers": {
    "cardinal": {
      "command": "cardinal",
      "args": ["mcp", "--remote", "https://<your host>"],
      "env": { "CARDINAL_TOKEN": "<your token>" }
    }
  }
}
```

(Behind an access proxy, replace `env` with `CARDINAL_ACCESS_CLIENT_ID` and `CARDINAL_ACCESS_CLIENT_SECRET`.) For a local database use `"args": ["mcp", "--data-dir", "<a folder for the database>"]` and no `env`.

Claude Desktop starts the command with its own environment, which often lacks the `PATH` of your shell. If the server does not appear, replace `cardinal` with its absolute path (`which cardinal` shows it).

## claude.ai

claude.ai connects from Anthropic's cloud, so the server must be reachable from the internet over HTTPS: the Cloudflare Tunnel in the reference deployment does that, a service on your home network does not.

1. In claude.ai, open *Settings*, *Connectors*, and add a custom connector.
2. Give the URL `https://<your host>/mcp`.
3. Give the credentials the way the connector form offers: as request headers (the form's headers section is for fixed credentials such as an API key), `Authorization: Bearer <your token>` in token mode, or the two `CF-Access-Client-Id` and `CF-Access-Client-Secret` headers behind Cloudflare Access.

Cardinal has no OAuth sign-in of its own, so a connector that can only do OAuth cannot reach it; use Claude Code or Claude Desktop with `--remote` from a computer instead. What the connector form offers, and which header names it accepts, is up to claude.ai and changes: see [Anthropic's documentation on custom connectors](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp). Once it is added, enable the connector in a conversation and ask the agent to read the authoring guide and `list_courses`.

## Other MCP clients

Any client that speaks MCP can connect either way:

- **Streamable HTTP**: the endpoint is `https://<your host>/mcp`. Send the credentials above as request headers on every request and the headers `Accept: application/json, text/event-stream` and `Content-Type: application/json` as the protocol asks. To try it by hand:

  ```bash
  curl -X POST https://<your host>/mcp \
    -H "Authorization: Bearer <your token>" \
    -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" \
    -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"curl","version":"1"}}}'
  ```

  An answer that starts with `event: message` and a `result` means it works; `401` means the credentials are missing or wrong.
- **stdio**: the command is `cardinal mcp` (with `--remote <address>` and the credentials in its environment to relay to a server).

## What was checked

Each setup above was run against a real `cardinal serve` in token mode, started the documented way:

- the HTTP endpoint answered `401` without the token and an `initialize` result with it;
- Claude Code (`claude mcp add` and `claude mcp list`) connected over HTTP with the bearer header, over stdio with `--remote` and the token in `CARDINAL_TOKEN`, and over stdio on a local database;
- a client built on the MCP SDK connected the same three ways and called `list_courses` and `list_tools` through each.

Not checked, because it cannot be done from the machine this was written on: the claude.ai connector form, Claude Desktop's own configuration screen, and Cloudflare Access itself (the service-token headers are the ones `cardinal mcp --remote` sends, and the server-side check is covered by cardinal's tests). If one of those steps differs from this page, trust the product's screen and fix this page.

## When it does not work

| You see | Why | What to do |
| --- | --- | --- |
| `401`, or "refused the request (HTTP 401)" from `cardinal mcp --remote` | no credentials, or the wrong ones, or a cookie from an earlier token | check `CARDINAL_TOKEN`, or the two service-token variables, against the server's settings |
| `403` from an access proxy | the service token is not allowed by the application's policy | add a *Service Auth* policy for the token |
| "Could not reach the cardinal server" | wrong address, the server is down, or a firewall | open the address in a browser; `/healthz` answers without credentials |
| `421` or "Invalid Host header" on a loopback server | the request used a name other than `localhost` or `127.0.0.1` | connect to `localhost`, or run the server behind a token or proxy |
| the server shows no tools in Claude Desktop | the command did not start | run the same command in a terminal; use its absolute path |
| `add_widget` returns `verification.state: unavailable`, and a card that uses the widget cannot be published | the server has no headless browser to check the widget with | install the `walkthrough` extra and `playwright install chromium` where `cardinal serve` runs (the container image already has both, so this means a host install without them), then call `verify_widget` |
