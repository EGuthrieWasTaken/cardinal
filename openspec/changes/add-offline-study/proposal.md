# Proposal: Offline study in the installed app (M5)

## Why

An app on the phone gets opened where the connection is poor: in transit, in a basement lecture hall, in an exam-day waiting room. After M1 the installed app opens offline but cannot study. Published lessons are small, so the app can keep them on the device and queue answers until the server is reachable, without giving up the server as the single source of progress.

## What Changes

- Keep the published content of recently opened lessons, and of lessons the learner pins, on the device.
- Record answers, resets and resume positions on the device while offline, and send them to the server in order once it is reachable, with no loss and no duplicates.
- Show a small offline marker and the count of unsynced answers, in the drawer and the lesson home, not as a control on the card screen.
- Keep attempts made offline against older card revisions under the revision they were answered on, following the M1 stale-answer rule.
- Ask the browser for persistent storage, and warn when unsynced answers could be lost.

**Milestone:** M5. This can move ahead of M3 or M4 if phone use calls for it, because it depends only on M1. **Gate:** a lesson studied in airplane mode syncs with no lost answers.

**Out of scope:** editing content offline, offline MCP, and offline exports.

## Capabilities

### New Capabilities

- `offline-study`: on-device lesson caching, the queue of offline actions and its sync, offline indicators, and storage safety.

### Modified Capabilities

None. The `installable-app` app-shell caching from M1 is unchanged; this change adds content and an action queue beside it.

## Impact

- The service worker gains content caching. The player gains an on-device action queue in IndexedDB.
- The attempts API accepts client-generated attempt ids and processes them idempotently.
- Lesson home gains "keep offline" pinning.
