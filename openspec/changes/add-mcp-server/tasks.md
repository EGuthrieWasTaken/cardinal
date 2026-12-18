# Tasks

## 1. MCP plumbing

- [x] 1.1 Mount the SDK's streamable HTTP server at `/mcp` behind the access-mode middleware; verify an unauthenticated call gets 401 in token and trusted-proxy modes
- [x] 1.2 Add `cardinal mcp` over stdio, locally and with `--remote`; verify with a test client that both transports list identical tools
- [x] 1.3 Add the error convention and per-call transactions; verify a failing batch leaves the database unchanged

## 2. Revisions

- [x] 2.1 Add the append-only revisions table, latest and latest-published pointers, and `rev` on attempts; verify with a migration test on an M1 database
- [x] 2.2 Add `get_card_history` with JSON Patch diffs and `rollback_card`, including restoring deleted cards; verify history, rollback and restore with tests
- [x] 2.3 Reserve ids of deleted cards; verify creating a card with a deleted id fails with a restore hint
- [x] 2.4 Serve each card's latest published revision to the player and the study API; verify with a browser test that a card with a held-back edit shows as last published and that publishing it shows the new content

## 3. Content tools

- [x] 3.1 Add `list_courses`, `get_course` and `put_lesson`; verify with tool tests
- [x] 3.2 Add `create_cards`, `move_card`, `delete_card` and `get_card`, including lookup by screen number; verify the number lookup matches what the player shows
- [x] 3.3 Add `update_card` with merge-patch `set` and unique-text `replace`, auto-republishing on pass and holding back on fail; verify the gate scenario "add a worked step" takes one call
- [x] 3.4 Add `validate` and `publish` with partial publishing; verify with a chapter holding one bad card

## 4. Learner-state tools

- [x] 4.1 Add `get_progress` with course, lesson and date filters; verify with seeded attempts
- [x] 4.2 Add `get_mistakes` grouped by tag and misconception; verify counts with seeded attempts
- [x] 4.3 Add `start_review` weighted toward recent mistakes; verify selection and missing-summary markers

## 5. Agent guidance

- [x] 5.1 Add `list_widgets` from the widget schemas; verify every library widget appears with a valid schema
- [x] 5.2 Write the authoring guide and serve it as a prompt and a resource; verify each validation rule it states is enforced by a test

## 6. Export and import

- [x] 6.1 Add the scheduled and on-demand export with the fixed serializer; verify that an unchanged export writes nothing
- [x] 6.2 Add git commits when the export directory is a working tree; verify one commit per changed export and none otherwise, using a temporary repository
- [x] 6.3 Make import revision-aware; verify re-importing an export creates no revisions

## 7. Custom widgets

- [x] 7.1 Add custom widget storage, revisions and MCP tools to add and update them; verify with tool tests
- [x] 7.2 Add the sandbox frame, its message protocol and CSP; verify with browser tests that fetch, storage and parent access fail
- [x] 7.3 Extend the walk-through to custom widgets and block publishing cards that use a failing one; verify with a widget that throws
- [x] 7.4 Add the promotion alias; verify a card using a promoted widget renders without edits

## 8. Docs and gate

- [ ] 8.1 Write `docs/mcp.md` covering claude.ai, Claude Code, Claude Desktop and generic MCP clients; verify each setup against a running instance
- [ ] 8.2 During a study session, have an agent fix a card the learner points at; verify the M2 gate: one call, and the fix is visible on the learner's next view of the card
