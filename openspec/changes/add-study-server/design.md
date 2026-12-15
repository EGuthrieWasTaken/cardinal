# Design: Study server, shared progress and installable app (M1)

## Context

After M0 there is a lesson JSON format, a static player and a Python validator package. M1 adds the server that later milestones (MCP, ingest, exports) extend, and makes the player installable. The reference deployment is one container on a home server, reached through a tunnel with an authenticating access proxy (Cloudflare Tunnel and Access). The same service must also run on the learner's laptop. See proposal.md for the motivation.

## Goals / Non-Goals

**Goals:**

- One process and one port. Adding MCP in M2 adds a route, not a service.
- An installed app on desktop and phone that feels native enough to replace opening a URL.
- Data in one directory that is easy to back up.

**Non-Goals:**

- Studying with no connection (M5). The app shell is cached in M1, but content and attempts still need the server.
- Multiple users, sign-up or roles.
- Native app wrappers (Tauri, Capacitor, Electron). They can be revisited if PWA limits get in the way.

## Decisions

### Python, FastAPI, SQLite

The server is a Python 3.12+ FastAPI app served by Uvicorn, with SQLite in WAL mode in the data directory. This matches the M0 validator, the official MCP Python SDK used in M2, and the Python tooling already used for course material. Schema changes ship as numbered SQL migrations applied at startup.
*Alternatives:* Node with the TypeScript MCP SDK, which would put the server and player in one language but lose the Python statistics stack the validator needs; or Postgres, which is unnecessary for one learner and adds a second service.

### PWA over native wrappers

The learner leans toward a browser-based app, and a PWA gives installation on desktop (Chromium browsers) and phones (Android, and iOS through Add to Home Screen) from one codebase with no store. A server-held progress state also sidesteps the main PWA weakness, browsers evicting local storage. If that ever stops being enough, Tauri or Capacitor can wrap the same web assets.

### Hand-written service worker, no build step

The service worker caches a versioned app-shell list, the same files the player loads, cache-first under a cache named with the app version. API calls go network-only in M1. A new worker installs in the background and takes over on the next launch (`skipWaiting` is not called automatically). The player shows a small "Update ready" notice in the Contents drawer, not on the card screen.
*Alternative:* Workbox. Rejected because it needs a build step for little gain at this size.

### Working behind an access proxy

The manifest link uses `crossorigin="use-credentials"`, so the proxy's cookie is sent with it. API responses that redirect to a sign-in page (an opaque or HTML response where JSON was expected) are detected and shown as "Sign in again", with a link opening the start page as a top-level navigation, which lets the proxy run its sign-in flow.

### Access modes

- **Loopback (default):** no authentication. The service binds to `127.0.0.1`.
- **Token:** `CARDINAL_TOKEN` is set. API and MCP clients send `Authorization: Bearer <token>`. Browsers pair once by opening `/pair#<token>`. The fragment stays out of server logs, and the page posts the token and receives a long-lived HttpOnly, SameSite=Strict cookie. This is a one-time pairing link, not a login screen.
- **Trusted proxy:** `CARDINAL_TRUST_PROXY=cloudflare-access` with team domain and audience settings. Every request must carry a valid `Cf-Access-Jwt-Assertion`, which is verified against the team's signing keys, so a request that bypasses the tunnel is refused.

Binding to a non-loopback address with neither token nor trusted-proxy mode set stops startup with an error.

### API shape

A small JSON API under `/api/` serves the player: lessons, progress, attempts and position. Routes are left to the builder. The player keeps the internal progress-store interface from M0 and swaps in a server-backed implementation.

### Device label

On first run the player generates a random device id, stored in `localStorage`, plus a coarse label from the user agent ("Android phone", "Mac desktop"). Both are sent with every attempt. They are for the learner's and agents' context only, never for access.

### Revisions before M2

Content-history (M2) brings full revisions. M1 needs only enough to detect a changed answer key. Each card stores an answer-key fingerprint, a hash of the type-specific answer fields, and each attempt records it. A mismatch marks the card as needing a new answer. M2 replaces the fingerprint with a revision id and keeps the fingerprint comparison.

### Packaging

- `pyproject.toml` with a `cardinal` entry point (`serve`, `validate`, `import`). It installs with `uv tool install` or `pipx`.
- A Dockerfile based on `python:3.12-slim`, running as a non-root user, with `/data` as a volume and a `HEALTHCHECK` against `/healthz`.

## Risks / Trade-offs

- [iOS PWAs have quirks: no install prompt, limited background work] → M1 needs only home-screen launch, which iOS supports. The docs explain Add to Home Screen.
- [The access proxy's session expiring inside the installed app could look like a broken app] → explicit detection and a "Sign in again" notice, as above.
- [SQLite on a network share can corrupt under WAL] → the deploy docs require the data directory on local disk, which is the default for container volumes on the reference server.
- [Token-mode pairing cookie theft] → HttpOnly, Secure when served over HTTPS, SameSite=Strict, and rotating `CARDINAL_TOKEN` invalidates all pairings.

## Migration Plan

The M0 browser progress is keyed by card id but stored per browser. On first contact with the server, the player offers once to upload that browser's M0 progress as attempts labelled with the device. Nothing else migrates.
