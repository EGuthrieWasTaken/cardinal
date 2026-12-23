# Design: MCP server for agent authoring and review (M2)

## Context

After M1, cardinal is one FastAPI service with SQLite, a JSON importer and server-side progress. Agents are the only authors, and the primary one is Claude, used from claude.ai, Claude Code and voice sessions. The reference deployment reaches the service through an authenticating proxy, which accepts service tokens for non-browser clients. See proposal.md for the motivation.

## Goals / Non-Goals

**Goals:**

- Every common fix is one tool call. If a fix needs more than one call, the format or the tool surface is wrong.
- Any MCP-capable agent can author well from the tool descriptions and the authoring guide alone.
- Every change can be undone, and all content can be read without the database.

**Non-Goals:**

- The server reading source files. Agents read them with their own tools (file stores, transcription) and pass in what they learned. M3 adds the source register.
- An in-app model that writes lessons.

## Decisions

### Official MCP Python SDK, mounted in the same app

The MCP server is built with the official Python SDK. Its streamable HTTP app is mounted at `/mcp` inside the FastAPI service, so it shares the database, settings and access-mode middleware. `cardinal mcp` runs the same server over stdio. By default it opens the local data directory. With `--remote <url>` it relays to a remote cardinal over HTTP, using `CARDINAL_TOKEN` or proxy service-token headers from the environment, so a laptop agent can author against the home server.
*Alternative:* a separate MCP process talking to the API. Rejected because it doubles deployment for no gain.

### Tool design for one-call edits

- `update_card` takes `{id, set: {...}, replace: [{field, old, new}]}`. `set` is a JSON merge patch over the card's fields. `replace` does exact, unique text substitution in text fields. Both apply atomically, then validation runs.
- An edit that passes validation is republished in the same call. One that fails stays a draft, the player keeps the last published revision, and the call returns the findings. Learners never see broken content, and good fixes appear at once.
- Inputs are JSON-schema typed, so clients can show and check arguments. Errors are tool results with `isError` and a message of the form "card `x`, field `y`: problem; fix: ...".

### Screen numbers

The player shows "n of N" over published cards in lesson order. `get_card(lesson, number)` resolves the number against the same ordering at call time and returns the id, so later calls can use the id.

### Revisions table

`card_revisions(card_id, rev, time, client, op, content_json)`, append-only. The current card row points to its latest and latest-published revisions. Diffs are computed on request (JSON Patch between consecutive `content_json`). The client name comes from the MCP `clientInfo` plus the transport, such as "claude-ai via http" or "claude-code via stdio". Attempts gain `rev`, and M1's answer-key fingerprint stays for the stale-answer rule.

### Export

An in-process scheduler runs the export nightly at a configurable time, and `export_now` runs it on demand. Files go to `<export_dir>/<course-id>/<lesson-id>.json`, plus `course.json`, using the M0 fixed serializer so diffs stay small. If `<export_dir>` is a git working tree, the server runs `git add` and `git commit -m "cardinal export: N cards changed in L lessons"`. Pushing is left to the host's own git setup, and no credentials pass through cardinal. Export never deletes files it did not write.

### Custom widget sandbox

Custom widgets render in an `<iframe sandbox="allow-scripts">` without `allow-same-origin`, so the frame has an opaque origin. Its `srcdoc` sets a Content-Security-Policy of `default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'`. The player posts `{type: "params", params}`, and the widget posts `{type: "readout", values}`. Messages are checked against the readout schema. Promotion is a pull request that adds the widget to `web/widgets/`, plus an alias row mapping `custom:<course>/<name>` to the library name, so cards need no edit.

### Authoring guide

A Markdown document in the repository, served as an MCP prompt (`authoring-guide`) and as a resource (`cardinal://guide/authoring`). It is versioned with the code, so the rules agents read always match the rules validation enforces.

### Connecting Claude

- claude.ai: add a custom connector pointing at `https://<host>/mcp`, with the access proxy's service-token headers or the bearer token.
- Claude Code and Claude Desktop: `cardinal mcp` over stdio, locally or with `--remote`.

The exact steps go in `docs/mcp.md`.

## Risks / Trade-offs

- [A large tool surface confuses agents] → keep tool descriptions short, put conventions in the authoring guide, and group tools by name prefix only where it helps.
- [Auto-republishing could ship an edit the learner did not want] → every edit is a revision with one-call rollback, and the learner sees "updated" in the drawer for cards changed since their last visit.
- [Committing to the export repository could conflict with other writers] → cardinal writes only its own files under its own directory, and commit failures are logged and retried at the next run, never forced.
- [Sandboxed widgets cannot use the shared math helpers (the statistics functions in `stats.js`)] → the sandbox page injects a read-only copy of the `stats.js` helpers into the frame.

## Open Questions

- Should `start_review` record the learner's spoken answers as attempts? Deferred: voice reviews are conversational, and recording them needs an answer format first.
