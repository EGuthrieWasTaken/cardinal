# Proposal: Study server, shared progress and installable app (M1)

## Why

In the prototype, progress lived in one browser, so a phone and a laptop disagreed about what had been studied. There was also no record of wrong answers an agent could read. The learner wants cardinal as an app on a laptop and later a phone, without app stores. An installable web app (PWA) served by cardinal's own server provides that, and the same server becomes the single source of progress.

## What Changes

- Add the cardinal server: one service that hosts the player, the lesson content, the app's HTTP API and a SQLite database.
- Record every answer on the server as an attempt keyed by card id. Every device shows one progress state.
- Resets hide answers but keep their history. The resume position follows the learner between devices.
- Make the player an installable PWA: a manifest, a service worker caching the app shell, and no third-party requests.
- Ship cardinal as a container image for a home server and as a command-line package for the learner's own computer.
- Default to safe access: listen on loopback only, unless a bearer token or a trusted authenticating proxy is configured.

**Milestone:** M1. **Gate:** one lesson studied on a phone and a laptop shows one progress state.

**Out of scope:** MCP (M2), ingest (M3), exports (M4), and studying with no connection (M5). In M1 the installed app opens without a connection but says it cannot reach the server.

## Capabilities

### New Capabilities

- `progress-tracking`: attempts stored on the server, one progress state across devices, resets that keep history, the resume position, and progress summaries.
- `installable-app`: installing cardinal from the browser on desktop and phone, app-shell caching, same-origin assets and updates.
- `self-hosting`: how cardinal runs. One service and one data directory, as a container or a local package, with no accounts and safe access defaults.

### Modified Capabilities

None. The player's behavior from `card-player` (M0) is unchanged; only where progress is stored moves.

## Impact

- New: the server package, the database and its migrations, the HTTP API the player uses, the manifest and service worker, a Dockerfile and a command-line entry point.
- The M0 player's browser-only progress store is replaced by the server-backed one behind the same internal interface.
- The deployment documentation moves into `docs/deploy.md`.
