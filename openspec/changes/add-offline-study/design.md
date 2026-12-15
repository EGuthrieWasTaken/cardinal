# Design: Offline study in the installed app (M5)

## Context

M1 caches the app shell and keeps every piece of progress on the server, and the server stays the only source of truth. M2 adds card revisions, and attempts record the revision they answer. See proposal.md for the motivation.

## Goals / Non-Goals

**Goals:**

- Studying offline behaves like studying online, and the only visible difference is the small offline marker.
- No answer is lost or counted twice.

**Non-Goals:**

- Offline content editing or conflict resolution for content. Agents edit only on the server.
- Peer-to-peer sync between devices. Devices sync only with the server.

## Decisions

### Content cache in the service worker

Lesson API responses are cached stale-while-revalidate, keyed by lesson and published revision set, in a `content-v1` cache separate from the app shell. The service worker keeps the five most recent lessons plus pinned ones and evicts the rest least-recently-used. Widget code is already in the app shell. Custom widget code is cached with the lessons that use it.

### Outbox in IndexedDB

Every action (answer, reset, position) is written to an IndexedDB outbox first, then sent, whether online or not. One code path keeps offline behavior from being a rarely tested branch. Each action carries a client-generated UUIDv7 id, and the server stores those ids and ignores repeats, which makes sending idempotent. The outbox drains in id order. The UUIDv7 time ordering matches the order of the actions.

### When to sync

The outbox drains on page load, on the `online` event, on visibility regained, and after each new action. Background Sync is used where the browser supports it, mainly Chromium. It is not available on iOS or in Firefox, so the foreground triggers are the baseline.

### Applying resets and positions

A reset carries its time. The server applies queued actions in time order, so answers made after an offline reset count, and answers before it are hidden as usual. For resume position, the most recent one wins.

### Storage persistence

The app calls `navigator.storage.persist()` the first time a lesson is pinned or the first time an action is queued offline. iOS home-screen apps are exempt from Safari's seven-day eviction of script-writable storage for websites, but eviction under storage pressure is still possible, hence the warning.

## Risks / Trade-offs

- [A device offline for a long time syncs answers to cards that were deleted since] → the server records them against the deleted card's revision, where they stay in the history and are restored with the card if it is rolled back.
- [Clock skew on the device misorders actions] → the server orders by UUIDv7 time within one device's batch, and compares to server time only to reject actions dated in the future, which are then clamped to receive time.
- [Cached lessons show stale content after an agent's fix] → stale-while-revalidate updates the cache on the next online open, and the drawer's "updated" marker from M2 still applies.
