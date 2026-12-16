# Tasks

## 1. Service skeleton

- [x] 1.1 Add the FastAPI app, settings (port, data directory, access mode) and the `cardinal serve` command; verify `cardinal serve` answers on loopback and prints its address
- [x] 1.2 Add SQLite with WAL, numbered migrations and the courses, lessons, chapters, cards and attempts tables; verify migrations apply to an empty data directory and are idempotent on restart
- [x] 1.3 Add `cardinal import <path>` loading M0 lesson JSON into the database; verify that importing the four finals lessons and exporting them again is byte-identical to the input
- [x] 1.4 Add `/healthz`; verify it answers 200 with status and version and reveals no content

## 2. Access modes

- [x] 2.1 Refuse non-loopback binding without an access mode; verify with a startup test
- [x] 2.2 Implement token mode with bearer headers and the `/pair` cookie flow; verify requests with no token, a wrong token and a rotated token get 401
- [x] 2.3 Implement trusted-proxy mode verifying access assertions against configured keys; verify with signed test assertions that valid ones pass and expired or wrong-audience ones get 401
- [ ] 2.4 Document all three modes in `docs/deploy.md`; verify each documented configuration starts as described

## 3. Progress on the server

- [x] 3.1 Add API routes for lessons, progress, attempts and resume position; verify with API tests
- [x] 3.2 Record attempts with card id, answer-key fingerprint, answer, correctness, misconception, mode, time and device; verify with an API test for each card type
- [x] 3.3 Implement resets that hide answers and keep history; verify that a reset chapter shows unanswered while its attempts remain queryable
- [x] 3.4 Implement progress summaries and stale-answer detection on answer-key changes; verify with tests that insert, move and edit cards around answered ones
- [ ] 3.5 Swap the player's progress store to the server-backed one and add the one-time M0 progress upload; verify with a browser test

## 4. Installable app

- [ ] 4.1 Add the manifest and regular and maskable icons; verify the app passes the browser's installability check
- [ ] 4.2 Add the service worker with the versioned app-shell cache and the "cannot reach server" state; verify with a browser test that blocks the server after first load
- [ ] 4.3 Add the next-launch update flow and the "Update ready" notice in the drawer; verify that a deployed version change takes effect on reload and never mid-lesson
- [ ] 4.4 Add credentialed manifest loading and the "Sign in again" notice for expired proxy sessions; verify with a test proxy that returns sign-in redirects
- [ ] 4.5 Verify that a full lesson run makes same-origin requests only

## 5. Packaging

- [ ] 5.1 Add `pyproject.toml` with the `cardinal` entry point; verify `uv tool install .` then `cardinal serve` works on a clean machine
- [ ] 5.2 Add the Dockerfile with a non-root user, `/data` volume and health check; verify data survives removing and recreating the container
- [ ] 5.3 Extend `.github/workflows/ci.yml` with API tests and a container image build, each added to the `ci` gate's `needs`; verify both jobs run and pass on the pull request

## 6. Gate

- [ ] 6.1 Study one imported lesson partly on a phone and partly on a laptop, both using the installed app; verify the M1 gate: both show one progress state
