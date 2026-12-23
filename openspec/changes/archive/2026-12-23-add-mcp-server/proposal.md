# Proposal: MCP server for agent authoring and review (M2)

## Why

Agents write cardinal's content. In the prototype every fix meant regenerating a whole artifact. "Add that worked step to the card" should take one call in the middle of a study session, and agents need to read the learner's progress and mistakes to write targeted cards. This milestone is the core of cardinal: once an agent can edit cards through MCP, cardinal already beats building artifacts by hand.

## What Changes

- Add an MCP server to the cardinal service (streamable HTTP) and to the command-line package (stdio), with one set of tools on both.
- Add tools to orient (`list_courses`, `get_course`), shape lessons (`put_lesson`) and edit cards by id (`create_cards`, `update_card`, `move_card`, `delete_card`, `get_card`).
- Add tools to check and publish content (`validate`, `publish`).
- Add tools to read the learner's state (`get_progress`, `get_mistakes`), start a review (`start_review`) and list widgets (`list_widgets`).
- Publish an authoring guide, as an MCP prompt and resource, so any agent writes cards in the house style.
- Keep a revision for every content change, with history and rollback (`get_card_history`, `rollback_card`).
- Export all content as lesson JSON nightly and on demand, committing to git when the export folder is a git working tree. Add a re-import.
- Let agents add sandboxed custom widgets when no library widget fits, and later promote them into the library.

**Milestone:** M2. **Gate:** an agent fixes a card mid-session in one call.

**Out of scope:** registering course sources, course maps and notation sheets (M3), and exam rules and exports (M4).

## Capabilities

### New Capabilities

- `mcp-server`: the tool surface agents use, its transports, access control and error behavior.
- `content-history`: revisions, history, rollback, reserved ids, the scheduled JSON export to git, and import.
- `custom-widgets`: agent-written widgets run in a sandbox, versioned like cards and promotable into the library.

### Modified Capabilities

None.

## Impact

- New: the MCP endpoint at `/mcp` on the main service and a `cardinal mcp` stdio command; a revisions table; an export scheduler; a custom-widget sandbox page.
- The M1 answer-key fingerprint on attempts is joined by the revision id. The stale-answer rule from `progress-tracking` is unchanged.
- The deployment documentation gains how to connect Claude (claude.ai custom connector, Claude Code and Claude Desktop) and other MCP clients.
