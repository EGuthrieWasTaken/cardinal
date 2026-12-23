# Running and deploying cardinal

Cardinal is one service on one port. It serves the player, the app's HTTP API and the health check, and it keeps everything it stores in one data directory. There are no accounts and no sign-in screens inside cardinal: **access control belongs to the deployment**, and cardinal offers three access modes to pick from.

| Mode | For | Who may reach the service |
| --- | --- | --- |
| [Loopback](#mode-1-loopback-the-default) (the default) | studying on the computer that runs it | only that computer |
| [Token](#mode-2-bearer-token) | a home server or a VPS without an access proxy | requests that carry the token |
| [Trusted proxy](#mode-3-trusted-proxy-cloudflare-tunnel-and-access) | a home server behind a tunnel and an authenticating proxy | requests that carry the proxy's signed assertion |

Cardinal **refuses to start** on any address other than loopback unless one of the last two is configured (see [Safe by default](#safe-by-default)).

## Installing on a computer

From a checkout of the repository, with [uv](https://docs.astral.sh/uv/) (Python 3.11 or newer):

```bash
uv tool install .
cardinal import --bundled
cardinal serve
```

`cardinal` is then on your path from any folder; it carries the player, the lesson schema and the four lessons that ship with it, and needs no checkout next to it. `cardinal import --bundled` loads those lessons into the database; your own lessons come in with `cardinal import <file or folder>`. To update, run `uv tool install --reinstall .` from the new checkout. The container image runs the same package (see [Container](#container)).

## Settings

Everything is an environment variable; the `--host`, `--port` and `--data-dir` flags of `cardinal serve` override the first three.

| Variable | Default | What it does |
| --- | --- | --- |
| `CARDINAL_HOST` | `127.0.0.1` | address to listen on; anything but loopback needs an access mode |
| `CARDINAL_PORT` | `8765` | port; `0` picks a free one |
| `CARDINAL_DATA_DIR` | `~/.local/share/cardinal` | where the database lives (`/data` in the container image) |
| `CARDINAL_TOKEN` | unset | turns on [token mode](#mode-2-bearer-token); at least 16 characters |
| `CARDINAL_TRUST_PROXY` | unset | turns on [trusted-proxy mode](#mode-3-trusted-proxy-cloudflare-tunnel-and-access); the only supported value is `cloudflare-access` |
| `CARDINAL_ACCESS_TEAM_DOMAIN` | unset | the proxy team's domain, for example `<team>.cloudflareaccess.com` |
| `CARDINAL_ACCESS_AUDIENCE` | unset | the protected application's audience tag |
| `CARDINAL_ACCESS_KEYS` | unset | the proxy's signing keys as a JWKS document or the path of a file holding one; unset means they are fetched from the team domain |
| `CARDINAL_EXPORT_DIR` | unset | turns on the [export](#exporting-lessons): the folder the nightly export (and the `export_now` tool) writes lesson JSON into; created if missing |
| `CARDINAL_EXPORT_AT` | `03:00` | the time of day the nightly export runs, `HH:MM` in the server's local time (set `TZ` to change it); only used with `CARDINAL_EXPORT_DIR` |
| `CARDINAL_SECURE_COOKIES` | automatic | `1` or `0` forces the pairing cookie's `Secure` flag; by default it is set whenever the request arrived over HTTPS |
| `CARDINAL_ACCESS_CLIENT_ID` | unset | only for `cardinal mcp --remote` on an agent's own computer: the client id of the access proxy's service token, sent to the remote cardinal; needs `CARDINAL_ACCESS_CLIENT_SECRET` |
| `CARDINAL_ACCESS_CLIENT_SECRET` | unset | only for `cardinal mcp --remote`: the secret of that service token |

On the computer that runs `cardinal mcp --remote` (see [mcp.md](mcp.md)), `CARDINAL_TOKEN` is not a server setting: it is the bearer token to send to the remote cardinal. The server's own settings are read only by `cardinal serve`, `cardinal import` and `cardinal export`.

Setting both `CARDINAL_TOKEN` and `CARDINAL_TRUST_PROXY` is an error: pick one mode.

The configurations below are the ones the test suite starts (`tests/api/test_deploy_docs.py`), so they are known to work as described. Replace the `<placeholders>` and keep the rest.

## Mode 1: loopback, the default

Nothing to configure. Cardinal listens on `127.0.0.1`, asks for no credentials, and is reachable only from the same computer.

```env
# mode: loopback
CARDINAL_HOST=127.0.0.1
CARDINAL_PORT=8765
CARDINAL_DATA_DIR=<a folder for the database>
```

Start it with `cardinal serve`. It prints the address and the data directory:

```text
cardinal 0.1.0 is running at http://localhost:8765/
data directory: /home/you/.local/share/cardinal
```

Open that address in a browser. Studying on the same computer needs nothing else.

## Mode 2: bearer token

Use this when cardinal listens on a network address and nothing in front of it authenticates requests. Every request must then carry the token. Make one that is long and random:

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(32))'
```

```env
# mode: token
CARDINAL_HOST=0.0.0.0
CARDINAL_PORT=8765
CARDINAL_DATA_DIR=<a folder for the database>
CARDINAL_TOKEN=<your long random token>
```

- **Browsers.** Open `https://<your host>/pair#<your token>` once on each browser or device. The page exchanges the token for a cookie and removes it from the address bar. The token sits in the URL's fragment, which a browser never sends, so it stays out of server and proxy logs. The cookie holds a keyed hash of the token, not the token; it is `HttpOnly` and `SameSite=Strict`, lasts about 400 days and is `Secure` whenever the request came over HTTPS.
- **Scripts and tools.** Send `Authorization: Bearer <your token>`.
- **Anything else** gets `401` and no content. Only `/healthz` and the pairing page are open.
- **Rotating the token** (change `CARDINAL_TOKEN` and restart) ends every earlier pairing: each browser is asked to pair again.

Token mode protects the service only as well as the connection it travels over. Use HTTPS on any network you do not control (see [Installing on a phone](#installing-on-a-phone)).

## Mode 3: trusted proxy (Cloudflare Tunnel and Access)

This is the reference deployment: cardinal in a container on a home server, reached from anywhere through a Cloudflare Tunnel that sits behind Cloudflare Access. Access authenticates you; cardinal trusts nothing it cannot verify, so it checks the signed assertion Access attaches to each request (`Cf-Access-Jwt-Assertion`) against the team's signing keys. A request that skips the tunnel and reaches the port directly has no valid assertion and gets `401`.

1. **Tunnel.** Create a tunnel whose public hostname points at cardinal's address on the server, for example `http://localhost:8765`, or the container's name and port on the tunnel's network.
2. **Access application.** In Cloudflare Zero Trust, add a self-hosted application for that hostname with a policy that allows only you. Set a long session duration, so the installed app seldom has to sign in again.
3. **Two values.** Note the team domain (`<team>.cloudflareaccess.com`) and the application's *Application Audience (AUD) tag*.
4. **Configure cardinal:**

```env
# mode: proxy
CARDINAL_HOST=0.0.0.0
CARDINAL_PORT=8765
CARDINAL_DATA_DIR=<a folder for the database>
CARDINAL_TRUST_PROXY=cloudflare-access
CARDINAL_ACCESS_TEAM_DOMAIN=<team>.cloudflareaccess.com
CARDINAL_ACCESS_AUDIENCE=<application audience tag>
```

Cardinal accepts an assertion only if it is signed with one of the team's keys (RS256), was issued by the team domain, names this application as its audience and has not expired (30 seconds of clock skew are allowed). It fetches the team's public keys from `https://<team>.cloudflareaccess.com/cdn-cgi/access/certs` and keeps them for an hour, so the server needs outbound HTTPS to that address.

If the server cannot make that request, or you would rather pin the keys, save the document at that address to a file, mount it, and point cardinal at it. Cardinal then makes no outbound request for keys. Cloudflare rotates its keys from time to time, so refresh the file when it does, or leave this option out.

```env
# mode: proxy with pinned keys
CARDINAL_HOST=0.0.0.0
CARDINAL_PORT=8765
CARDINAL_DATA_DIR=<a folder for the database>
CARDINAL_TRUST_PROXY=cloudflare-access
CARDINAL_ACCESS_TEAM_DOMAIN=<team>.cloudflareaccess.com
CARDINAL_ACCESS_AUDIENCE=<application audience tag>
CARDINAL_ACCESS_KEYS=<path of the keys file>
```

When Access's session ends, the installed app keeps what you have already answered, shows "Sign in again" in its menu and sends the saved answers once you have signed in; nothing is lost.

## Container

The `Dockerfile` in the repository builds the same package into an image that runs as an unprivileged user (uid 10001), keeps everything in the `/data` volume, listens on `0.0.0.0:8765` and has a health check on `/healthz`. Build it from a checkout; the project does not publish a prebuilt image.

```bash
docker build -t cardinal .
```

The image listens on all interfaces, so it **does not start without an access mode**: running it with no settings exits with status 2 and the message [below](#safe-by-default). Keep the settings in a file the server alone can read, for example token mode:

```bash
python3 -c 'import secrets; print("CARDINAL_TOKEN=" + secrets.token_urlsafe(32))' > cardinal.env
chmod 600 cardinal.env
```

```bash
docker run -d --name cardinal --restart unless-stopped \
  --env-file cardinal.env \
  -v cardinal-data:/data \
  -p 127.0.0.1:8765:8765 \
  cardinal
docker exec cardinal cardinal import --bundled
```

For [trusted-proxy mode](#mode-3-trusted-proxy-cloudflare-tunnel-and-access) put `CARDINAL_TRUST_PROXY`, `CARDINAL_ACCESS_TEAM_DOMAIN` and `CARDINAL_ACCESS_AUDIENCE` in that file instead of the token. Publishing the port only on `127.0.0.1` lets a tunnel running on the same host reach cardinal and nothing else on the network; a tunnel in another container can join cardinal's Docker network and the port need not be published at all.

- **Data survives the container.** All state is in the `cardinal-data` volume. `docker rm -f cardinal` and a new `docker run` with the same volume bring back every lesson, answer and place in a lesson. To update, rebuild the image, remove the container and run it again; the database migrates itself on startup.
- **Bind mounts.** To keep the data in a folder of your choosing, use `-v /srv/cardinal:/data` and make the folder writable by uid 10001 first: `chown 10001 /srv/cardinal`. Keep it on the server's local disk (see [The data directory](#the-data-directory)).
- **Health.** `docker ps` shows `healthy` once `/healthz` answers; the check needs no token in any mode.
- **Another base image.** `docker build --build-arg PYTHON_IMAGE=<image> .` builds on a different Python 3.11 or newer image, for instance a mirror of `python:3.12-slim`.

CI builds this image and runs exactly this sequence on every pull request: start, wait for healthy, import, answer, add a working, a broken and a looping custom widget through `/mcp` and see the browser check pass the first and fail the others, remove the container, start a new one on the same volume and look for the data (`tools/check_container.py`).

## Safe by default

Starting on a non-loopback address with neither mode set does not start the service. It exits with status 2 and says which settings would allow it:

```text
cardinal: Refusing to listen on '0.0.0.0' with no access control. Either listen on a loopback address (CARDINAL_HOST=127.0.0.1, the default), or set CARDINAL_TOKEN to require a bearer token, or set CARDINAL_TRUST_PROXY=cloudflare-access with CARDINAL_ACCESS_TEAM_DOMAIN and CARDINAL_ACCESS_AUDIENCE to trust a verified access proxy. See docs/deploy.md.
```

The same goes for an unusable token (shorter than 16 characters), a proxy mode that lacks its domain or audience, and both modes set at once.

## Health check

`GET /healthz` needs no credentials in any mode. It answers `200` with `{"status": "ok", "version": "<version>"}` while the database is reachable and `503` when it is not, and it says nothing else, so a container health check or an uptime monitor can use it.

## The data directory

All state is in `CARDINAL_DATA_DIR`: one SQLite database in WAL mode, created and migrated automatically at startup.

- Keep it on **local disk**. SQLite can corrupt on a network share (NFS, SMB), which is what WAL mode is least tolerant of. A container volume or bind mount on the server's own disk is fine.
- Run **one cardinal process** per data directory.
- **Back up** by stopping cardinal and copying the directory, or while it runs with `sqlite3 <data dir>/cardinal.db ".backup '<copy>'"`.
- **Lessons** come in with `cardinal import <file or folder>` (or `cardinal import --bundled` for the lessons that ship with cardinal) and go out, byte for byte, with `cardinal export <folder>`. Both take `--data-dir` and read `CARDINAL_DATA_DIR`. Importing validates first and changes nothing if a lesson has errors; an error in a card that is not published does not count, because such a card is imported as the draft it is (and named in the output, since it cannot be published until it is fixed).

## Exporting lessons

Set `CARDINAL_EXPORT_DIR` (or start `cardinal serve` with `--export-dir`) and cardinal writes every lesson out as lesson JSON each night at `CARDINAL_EXPORT_AT`, and whenever an agent calls the `export_now` tool. Each course gets a folder:

```text
<export dir>/<course id>/<lesson id>.json
<export dir>/<course id>/course.json
```

- The files use the same fixed serializer as `cardinal export`, and include drafts and edits not yet published, so a file is the course as last saved.
- A file that would not change is not touched, so an export that finds nothing new writes nothing and its folder's modification times stay put.
- Cardinal only ever writes its own files. It never deletes anything, including the file of a lesson that has since been removed.
- **Git.** If the export directory is a git working tree (or sits inside one), an export that differs from what git holds is committed, as one commit named `cardinal export: <N> cards changed in <L> lessons` whose body says which cards were added, changed, removed or moved in each lesson. Nothing changed means no commit. Only the files cardinal wrote are committed: other staged or modified files in the repository are left exactly as they are. The commit is authored by `cardinal <cardinal@localhost>`, is never signed, and runs the repository's own hooks; a commit git refuses (a failing hook, a merge in progress, a locked index) is reported in the export's `problems` and the log, nothing is forced, and the next export commits it. Cardinal never pushes: do that from the host with its own git setup, for example a cron job running `git push`. The container image does not include git, so in the image an export into a working tree is written but not committed, and the export says that git is missing; to commit from the container, build an image of your own that adds git to this one, or run `git add` and `git commit` from the host.
- **Coming back in.** `cardinal import <export dir>` reads an export like any folder of lessons (the `course.json` records are for reference and are skipped), so a git history of exports is also a backup. Importing the latest export again creates no revisions, since only a card whose content, chapter or lesson differs from the stored one gets a new revision; editing one card in a file and importing it creates exactly one.
- **What it leaves out.** An export holds lessons. A course's source register, map, settings and notation are only in the database, so back up the data directory too. Lessons imported into an empty database keep their published cards, but an edit to a card is held back until the files it cites are registered.
- Two lesson ids cannot be exported, because their files would be taken for something else: `course` (the course record) and `index` (the catalog that import skips). Such a lesson is named in the export's report and in the log; rename it.
- The nightly run happens only while `cardinal serve` is running. If the computer was asleep at that time the export runs when it wakes; if cardinal was not running, that night is skipped, and the next export covers everything anyway, since each one writes all content that differs from the files. `export_now` runs it at any time.
- `cardinal mcp` serves `export_now` too, from `--export-dir` or `CARDINAL_EXPORT_DIR`; with `--remote` it is the remote cardinal's directory that is used.

## Checking custom widgets

When an agent adds a one-off widget to a course (see [content-format.md](content-format.md)), the server runs it in a headless Chromium before any card can use it, so a widget that throws, reports nothing or reaches for the network never reaches a learner. That check needs Playwright and a Chromium: `pip install 'cardinal[walkthrough]'` and `playwright install chromium` where `cardinal serve` (or `cardinal mcp`) runs. `CARDINAL_CHROMIUM` names a Chromium executable to use instead of Playwright's own; give it a full Chromium rather than `chrome-headless-shell`, which lets a widget that loops freeze the check until it is stopped after a minute.

**The container image has both.** It installs Playwright and Chromium (with the system libraries it needs) under `/ms-playwright`, so the check runs inside the container as the unprivileged service user, and CI's container job adds a widget through the running server's `/mcp` endpoint to prove it. This makes the image about three times larger (roughly 0.5 GB without the browser, 1.7 GB with it). Where there is no browser (a `cardinal serve` on a host without the extra, or an image built without these steps), the check cannot run: a custom widget stays a draft, a card that uses it cannot be published, and the tool result says why (`verification.state` is `unavailable`). Library widgets, and every other tool, are unaffected.

## Installing on a phone

A browser installs cardinal as an app only from a secure origin: HTTPS, or `localhost` itself. A server reached over plain HTTP at a LAN address can be used in the browser but cannot be installed. Through the tunnel the address is HTTPS already.

- **Android (Chrome):** menu, *Install app*.
- **iPhone and iPad (Safari):** Share, *Add to Home Screen*.
- **Laptop (Chrome or Edge):** the install icon in the address bar.

Every device that uses the same address shares one progress state, because progress lives on the server. An installed app on iOS keeps its own browser storage, apart from Safari's; the one-time offer to upload progress from the first, browser-only version of the player finds only progress stored under the same address, so make the offer from the browser the progress is in.

New versions take effect the next time the app is launched, or when you accept the "Update ready" notice in its menu; never in the middle of a lesson.

## When something is wrong

| You see | Why | What to do |
| --- | --- | --- |
| `cardinal: Refusing to listen on …` | non-loopback address, no access mode | set `CARDINAL_TOKEN` or the proxy settings, or listen on loopback |
| `401` with a token configured | the request has no token, a wrong one, or a cookie from an earlier token | open `/pair#<token>` again, or send the bearer header |
| `401` in proxy mode | the request did not come through Access, or the audience, team domain or keys do not match | check `CARDINAL_ACCESS_AUDIENCE` and the team domain against the application; check the server can reach the certs address or use pinned keys |
| "Cannot reach the cardinal server" in the app | the server is down or unreachable | start it; the app keeps your answers and sends them when it is back |
| `/healthz` answers `503` | the database cannot be opened | check the data directory's permissions and free space |
