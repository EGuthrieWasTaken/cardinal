"""Tasks 4.1–4.5: the installable app: manifest, service worker, updates, proxy sign-in."""

from __future__ import annotations

import json
import re
import shutil
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

import pytest

from conftest import LAPTOP, PHONE, ROOT
from serverkit import server_lesson

COURSE, LESSON = "study-course", "study-lesson"
APP = "?test=1&sw=1"  # test hooks on, and the service worker on (it is off in test mode otherwise)


def open_app(page, base: str, hash_: str = "", query: str = APP):
    page.goto(f"{base}/{query}{hash_}")
    page.wait_for_selector(".lesson-link, .card-inner, [data-state]")
    return page


def controlled(page):
    """Wait until the service worker is installed, active and controlling this page."""
    page.wait_for_function("navigator.serviceWorker.controller !== null")
    return page


def cache_names(page) -> list[str]:
    return page.evaluate("caches.keys()")


@pytest.fixture
def server(live_server):
    s = live_server()
    s.load(server_lesson())
    return s


# -- 4.1 manifest and installability --------------------------------------------------------

def read(server, path: str):
    with urllib.request.urlopen(server.url + path, timeout=10) as r:
        return r.headers.get_content_type(), r.read()


def png_size(data: bytes) -> tuple[int, int]:
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def test_the_manifest_names_the_app_and_lists_regular_and_maskable_icons(server):
    kind, body = read(server, "/manifest.webmanifest")
    assert kind == "application/manifest+json"
    m = json.loads(body)
    assert m["name"] == "Cardinal" and m["display"] == "standalone"
    assert m["start_url"] and m["theme_color"] and m["background_color"]
    by_purpose: dict[str, set[str]] = {}
    for icon in m["icons"]:
        ctype, data = read(server, "/" + icon["src"])
        assert ctype == "image/png"
        w, h = (int(x) for x in icon["sizes"].split("x"))
        assert png_size(data) == (w, h), icon["src"]
        by_purpose.setdefault(icon["purpose"], set()).add(icon["sizes"])
    assert by_purpose == {"any": {"192x192", "512x512"}, "maskable": {"192x192", "512x512"}}


def test_maskable_icons_are_full_bleed_and_regular_icons_are_a_rounded_tile(new_page, server):
    page = new_page(**LAPTOP)
    page.goto(server.url + "/")
    corner_alpha = lambda src: page.evaluate(
        """async (src) => {
          const img = new Image(); img.src = src; await img.decode();
          const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
          const x = c.getContext('2d'); x.drawImage(img, 0, 0);
          return x.getImageData(1, 1, 1, 1).data[3];
        }""", src)
    assert corner_alpha("icons/icon-512.png") == 0
    assert corner_alpha("icons/icon-maskable-512.png") == 255


def test_the_page_links_the_manifest_with_credentials_and_the_touch_icon(server):
    _, html = read(server, "/")
    text = html.decode()
    assert re.search(r'<link rel="manifest" href="manifest.webmanifest" crossorigin="use-credentials">', text)
    assert 'rel="apple-touch-icon"' in text and 'name="theme-color"' in text


def installability(page) -> list[str]:
    """What the browser's own installability check reports for the open page (empty: installable)."""
    cdp = page.context.new_cdp_session(page)
    return [e["errorId"] for e in cdp.send("Page.getInstallabilityErrors")["installabilityErrors"]]


def app_manifest(page) -> dict:
    manifest = page.context.new_cdp_session(page).send("Page.getAppManifest")
    assert manifest["errors"] == []
    return json.loads(manifest["data"])


def test_the_browser_finds_the_app_installable(regular_page, server):
    open_app(regular_page, server.url)
    regular_page.evaluate("navigator.serviceWorker.ready")
    assert app_manifest(regular_page)["name"] == "Cardinal"
    assert installability(regular_page) == []


def test_the_installability_check_does_notice_a_page_with_no_manifest(regular_page, deployable):
    """A control for the test above: the same check reports a problem when the page links no manifest.

    (An empty icon list is not used for this: recent Chromium builds no longer treat it as an error.)
    """
    page_file = Path(__import__("os").environ["CARDINAL_ROOT"]) / "web" / "index.html"
    html = page_file.read_text(encoding="utf-8")
    without, n = re.subn(r'<link rel="manifest"[^>]*>', "", html)
    assert n == 1
    page_file.write_text(without, encoding="utf-8")
    open_app(regular_page, deployable.url)
    regular_page.evaluate("navigator.serviceWorker.ready")
    assert "no-manifest" in installability(regular_page)


# -- 4.2 the cached shell and the "cannot reach" state --------------------------------------

def shell_files(server) -> list[str]:
    _, js = read(server, "/sw.js")
    return json.loads("[" + re.search(r"const SHELL = \[(.*?)\];", js.decode(), re.S).group(1) + "]")


def test_the_service_worker_is_rendered_with_a_version_and_the_shell_list(server):
    kind, body = read(server, "/sw.js")
    text = body.decode()
    assert kind == "text/javascript" and "__CARDINAL" not in text
    files = shell_files(server)
    assert {"index.html", "js/app.js", "js/player.js", "css/player.css", "vendor/katex/katex.mjs",
            "vendor/figtree/figtree.css", "manifest.webmanifest", "icons/icon-192.png"} <= set(files)
    assert not [f for f in files if f.startswith(("lessons/", "api/")) or f in ("sw.js", "package.json")]
    assert any(f.startswith("vendor/katex/fonts/") for f in files) and any(f.startswith("widgets/") for f in files)
    with urllib.request.urlopen(server.url + "/sw.js", timeout=10) as r:
        assert r.headers["Cache-Control"] == "no-cache"


def test_the_shell_is_cached_under_a_versioned_name(new_page, server):
    page = new_page(**LAPTOP)
    open_app(page, server.url)
    controlled(page)
    (name,) = cache_names(page)
    assert re.fullmatch(r"cardinal-shell-[0-9a-f]{12}", name)
    cached = page.evaluate(
        "async (n) => (await (await caches.open(n)).keys()).map((r) => new URL(r.url).pathname)", name)
    assert sorted(cached) == sorted("/" + f for f in shell_files(server))
    assert not [c for c in cached if c.startswith("/api/")]


def test_the_installed_app_starts_from_the_cache_and_says_when_the_server_cannot_be_reached(new_page, server):
    page = new_page(**LAPTOP)
    open_app(page, server.url)
    controlled(page)
    server.stop()
    served = {}
    page.on("response", lambda r: served.update({urlparse(r.url).path: r.from_service_worker}))
    page.reload()
    page.wait_for_selector('[data-state="unreachable"]')
    assert page.locator("h1").inner_text() == "Cannot reach the cardinal server"
    assert page.locator("#retry").is_visible()
    assert page.title() == "Cardinal", "our page, not a browser error page"
    assert page.evaluate("document.fonts.check('16px Figtree')")
    assert served.get("/js/app.js") is True and served.get("/css/player.css") is True, "code came from the cache"
    assert page.errors == []


def test_no_server_and_no_cache_is_a_browser_matter_but_the_app_never_crashes_on_api_failure(new_page, server):
    page = new_page(**LAPTOP)
    page.route("**/api/**", lambda route: route.abort())
    page.goto(server.url + "/?test=1")
    page.wait_for_selector('[data-state="unreachable"]')
    page.unroute("**/api/**")
    page.click("#retry")
    page.wait_for_selector(".lesson-link")


# -- 4.3 updates ----------------------------------------------------------------------------

@pytest.fixture
def deployable(live_server, tmp_path, monkeypatch):
    """A server whose player files are a copy that tests can change, to play a deploy."""
    root = tmp_path / "root"
    shutil.copytree(ROOT / "web", root / "web", ignore=shutil.ignore_patterns("lessons"))
    shutil.copytree(ROOT / "schema", root / "schema")
    monkeypatch.setenv("CARDINAL_ROOT", str(root))
    app_js = root / "web" / "js" / "app.js"
    app_js.write_text(app_js.read_text() + "\nwindow.__build = 'v1';\n")
    s = live_server()
    s.load(server_lesson())

    def deploy(build: str) -> None:
        app_js.write_text(app_js.read_text() + f"\nwindow.__build = '{build}';\n")

    s.deploy = deploy
    return s


def build(page) -> str:
    return page.evaluate("window.__build")


def test_a_version_deployed_while_the_app_is_closed_runs_at_the_next_launch(new_page, deployable):
    page = new_page(**LAPTOP)
    open_app(page, deployable.url)
    controlled(page)
    assert build(page) == "v1"
    (old,) = cache_names(page)
    ctx = page.context
    page.close()
    deployable.deploy("v2")

    relaunched = ctx.new_page()
    relaunched.set_default_timeout(10000)
    relaunched.goto(deployable.url + "/" + APP)
    relaunched.wait_for_function("window.__build === 'v2'")
    relaunched.wait_for_selector(".lesson-link")
    (new,) = cache_names(relaunched)
    assert new != old, "the new version has its own cache and the old one is gone"


def test_a_deploy_never_swaps_code_in_the_middle_of_a_lesson(new_page, deployable):
    page = new_page(**LAPTOP)
    open_app(page, deployable.url, f"#/lesson/{COURSE}/{LESSON}")
    controlled(page)
    page.wait_for_selector(".card-inner")
    page.evaluate("window.__sameDocument = true")
    page.evaluate("window.__cardinal.player.goToCard('q-one')")
    page.locator('.opt[data-written="0"]').click()
    deployable.deploy("v2")
    page.evaluate("navigator.serviceWorker.getRegistration().then((r) => r.update())")
    page.wait_for_function("window.__cardinal.updates.ready === true")

    assert page.evaluate("window.__sameDocument") is True, "the page was not reloaded"
    assert build(page) == "v1", "the lesson keeps running the old version"
    assert page.locator('.card-inner[data-card="q-one"]').count() == 1 and page.locator(".opt[disabled]").count() == 3
    assert page.locator('[data-notice="update"]').count() == 0, "no notice on the card screen"
    assert page.locator("#card [data-notice], .top [data-notice]").count() == 0
    page.click("#menuBtn")
    assert "An update is ready" in page.locator('.drawer [data-notice="update"]').inner_text()

    page.reload()  # the learner reloads: the new version takes over before a card is shown
    page.wait_for_function("window.__build === 'v2'")
    page.wait_for_selector('.card-inner[data-card="q-one"]')
    assert page.locator(".opt[disabled]").count() == 3, "progress and place come from the server"


def test_accepting_the_update_notice_switches_to_the_new_version(new_page, deployable):
    page = new_page(**LAPTOP)
    open_app(page, deployable.url, f"#/lesson/{COURSE}/{LESSON}")
    controlled(page)
    page.wait_for_selector(".card-inner")
    deployable.deploy("v2")
    page.evaluate("navigator.serviceWorker.getRegistration().then((r) => r.update())")
    page.wait_for_function("window.__cardinal.updates.ready === true")
    page.click("#menuBtn")
    page.click("#apply-update")
    page.wait_for_function("window.__build === 'v2'")
    page.wait_for_selector(".card-inner")
    assert page.locator('[data-notice="update"]').count() == 0


def test_the_update_notice_also_shows_on_the_lesson_home(new_page, deployable):
    page = new_page(**LAPTOP)
    open_app(page, deployable.url)
    controlled(page)
    deployable.deploy("v2")
    page.evaluate("navigator.serviceWorker.getRegistration().then((r) => r.update())")
    page.wait_for_selector('main.home [data-notice="update"]')


def test_nothing_is_offered_when_nothing_changed(new_page, deployable):
    page = new_page(**LAPTOP)
    open_app(page, deployable.url)
    controlled(page)
    page.evaluate("navigator.serviceWorker.getRegistration().then((r) => r.update())")
    page.wait_for_timeout(500)
    assert page.evaluate("window.__cardinal.updates.ready") is False


# -- 4.4 behind an authenticating proxy -----------------------------------------------------

def test_the_manifest_request_carries_the_proxys_cookie_so_the_app_stays_installable(regular_page, server, access_proxy):
    proxy = access_proxy(server)
    page = regular_page
    proxy.sign_in(page.context)
    open_app(page, proxy.url)
    page.evaluate("navigator.serviceWorker.ready")
    assert app_manifest(page)["name"] == "Cardinal"  # fetched with the cookie, not bounced to sign-in
    assert installability(page) == []
    manifests = [r for r in proxy.log if r["path"] == "/manifest.webmanifest"]
    assert manifests and all(r["cookie"] for r in manifests), "an anonymous manifest request would be bounced to sign-in"


def test_an_expired_proxy_session_shows_a_notice_with_a_link_that_reaches_the_proxys_sign_in(new_page, server, access_proxy):
    proxy = access_proxy(server)
    page = new_page(**LAPTOP)
    proxy.sign_in(page.context)
    open_app(page, proxy.url, query="?test=1")
    page.wait_for_selector(".lesson-link")
    proxy.expire()
    page.click(".lesson-link")  # the app now asks for a lesson
    page.wait_for_selector('[data-state="signin"]')
    assert "Sign in again" in page.locator("h1").inner_text()
    link = page.locator("#signin")
    assert link.get_attribute("href").startswith(proxy.url + "/?signin=")

    link.click()  # a top-level navigation: the proxy redirects it to its sign-in, which returns here
    page.wait_for_selector(".lesson-link")
    assert page.url.startswith(proxy.url + "/?signin=")
    assert any(r["dest"] == "document" and r["path"].startswith("/?signin=") and not r["valid"] for r in proxy.log), \
        "the link's navigation reached the proxy while the session was still expired"
    assert page.errors == []


def test_the_installed_app_opened_after_the_session_expired_asks_to_sign_in_again(new_page, server, access_proxy):
    proxy = access_proxy(server)
    page = new_page(**LAPTOP)
    proxy.sign_in(page.context)
    open_app(page, proxy.url)
    controlled(page)
    proxy.expire()
    page.reload()  # the shell comes from the worker's cache; the API call meets the proxy's redirect
    page.wait_for_selector('[data-state="signin"]')
    page.click("#signin")  # must bypass the cached start page, or the proxy would never be asked
    page.wait_for_selector(".lesson-link")
    assert page.url.startswith(proxy.url + "/?signin=")


def test_answers_given_after_the_session_expired_are_kept_and_sent_after_signing_in(new_page, server, access_proxy):
    proxy = access_proxy(server)
    page = new_page(**LAPTOP)
    proxy.sign_in(page.context)
    open_app(page, proxy.url, f"#/lesson/{COURSE}/{LESSON}", query="?test=1")
    page.wait_for_selector(".card-inner")
    page.evaluate("window.__cardinal.player.goToCard('q-one')")
    proxy.expire()
    page.locator('.opt[data-written="0"]').click()
    page.wait_for_function("window.__cardinal.outbox.problem === 'signin'")
    page.click("#menuBtn")
    notice = page.locator('.drawer [data-notice="signin"]')
    assert "sign-in has expired" in notice.inner_text() and notice.locator("a").get_attribute("href").startswith(proxy.url + "/?signin=")
    assert server.attempts(COURSE) == []
    proxy.sign_in(page.context)  # signed in again (here in another tab of the same browser)
    page.evaluate("window.__cardinal.outbox.retryNow()")
    page.wait_for_function("window.__cardinal.outbox.pending === 0")
    assert [a["card"] for a in server.attempts(COURSE)] == ["q-one"]


# -- 4.5 same origin only -------------------------------------------------------------------

def test_a_full_lesson_run_makes_requests_to_the_servers_origin_only(new_page, live_server):
    server = live_server()
    from cardinal.server import catalog

    server.db.prepare()
    catalog.import_files(server.db, [ROOT / "web" / "lessons" / "regression" / "regression-you-can-push.json"])
    page = new_page(**LAPTOP)
    origin = urlparse(server.url).netloc
    seen: list[str] = []
    page.on("request", lambda r: seen.append(r.url))
    page.set_default_timeout(60000)
    open_app(page, server.url, "#/lesson/regression/regression-you-can-push", query="?test=1&sw=1")
    page.wait_for_selector(".card-inner")
    # Every card: render it (widgets included), answer the questions, move on.
    results = page.evaluate("window.__cardinal.walk()")
    assert len(results) > 5
    problems = [
        r for r in results
        if r["tex"] or r["widget"] or r["page"] or (r["answer"] is not None and not r["answer"]["ok"])
    ]
    assert problems == []
    assert len(seen) > 20
    foreign = [u for u in seen if urlparse(u).scheme in ("http", "https") and urlparse(u).netloc != origin]
    assert foreign == []
    assert page.evaluate("window.__cardinal.errors") == [] and page.errors == []
