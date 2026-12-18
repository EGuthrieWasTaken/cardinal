"""Task 7.2: custom widgets run in a sandboxed frame that can only exchange parameters and readouts."""

from __future__ import annotations

import json

import pytest

from conftest import open_lesson

HOST = "/web/js/widget-host.js"
NAME = "custom:a-course/probe"
SCHEMA = {"type": "object", "properties": {"n": {"type": "integer", "default": 3}}}


def record(code, *, readouts=("n", "doubled"), schema=SCHEMA, height=220):
    return {"widget": NAME, "rev": 1, "title": "Probe", "code": code, "params": schema, "height": height,
            "readouts": [{"name": r, "note": f"the {r}"} for r in readouts]}


def mount(page, code, *, params=None, start_timeout=None, **kw):
    """Mount a custom widget the way the player does, with the widget record fetched from a stub."""
    page.evaluate(
        """async ([host, rec, params, startTimeout]) => {
          const { mountWidget } = await import(host);
          const el = document.createElement('div');
          document.body.append(el);
          const t = (window.__t = { el, readouts: [], errors: [], violations: [], handle: null });
          t.handle = await mountWidget(el, { name: rec.widget, params }, {
            fetchWidget: async () => structuredClone(rec),
            onReadout: (r) => t.readouts.push(r),
            onError: (e) => t.errors.push(String(e.message ?? e)),
            onViolation: (v) => t.violations.push(v),
            ...(startTimeout ? { startTimeout } : {}),
          });
        }""",
        [HOST, record(code, **kw), params or {}, start_timeout],
    )


def state(page):
    return page.evaluate("({ readouts: __t.readouts, errors: __t.errors, violations: __t.violations, "
                         "frames: __t.el.querySelectorAll('iframe').length, text: __t.el.textContent })")


def wait_for_readouts(page, n=1):
    page.wait_for_function(f"window.__t.readouts.length >= {n}")


@pytest.fixture
def page(new_page, site):
    return open_lesson(new_page(), site)


# -- the protocol: parameters in, readouts out --------------------------------------------------------

def test_a_custom_widget_runs_in_a_frame_and_reports_its_readout(page):
    mount(page, "onParams((p) => readout({ n: p.n, doubled: 2 * p.n }));", params={"n": 4})
    wait_for_readouts(page)
    assert state(page)["readouts"] == [{"n": 4, "doubled": 8}]
    assert state(page)["frames"] == 1


def test_parameters_the_card_leaves_out_take_the_schemas_defaults(page):
    mount(page, "onParams((p) => readout({ n: p.n, doubled: 2 * p.n }));")
    wait_for_readouts(page)
    assert state(page)["readouts"] == [{"n": 3, "doubled": 6}]


def test_the_widget_draws_in_its_frame_and_the_frame_has_the_height_the_record_says(page):
    mount(page, "root.textContent = 'hello from the frame'; onParams(() => readout({ n: 1 }));", height=333)
    wait_for_readouts(page)
    frame = page.query_selector("iframe")
    assert frame.evaluate("f => f.getBoundingClientRect().height") == 333
    assert page.frame_locator("iframe").locator("#root").inner_text() == "hello from the frame"


def test_the_widget_hears_new_parameters_the_player_sends(page):
    mount(page, "onParams((p) => readout({ n: p.n }));", params={"n": 1})
    wait_for_readouts(page)
    page.evaluate("__t.handle.setParams({ n: 7 })")
    wait_for_readouts(page, 2)
    page.evaluate("__t.handle.setParams({})")  # what a card leaves out is the schema's default again
    wait_for_readouts(page, 3)
    assert state(page)["readouts"] == [{"n": 1}, {"n": 7}, {"n": 3}]


def test_a_widget_cannot_hand_another_widget_parameters(page):
    """Sibling frames can reach each other through `parent.frames`; only the app's messages are heard."""
    mount(page, "onParams((p) => readout({ n: p.n }));", params={"n": 1})
    wait_for_readouts(page)
    page.evaluate("""async (host) => {
      const { mountWidget } = await import(host);
      const el = document.createElement('div'); document.body.append(el);
      await mountWidget(el, { name: 'custom:a-course/other' }, { fetchWidget: async () => ({
        widget: 'custom:a-course/other', title: 'other', params: {}, height: 120, readouts: [{ name: 'n' }],
        code: "for (let i = 0; i < parent.frames.length; i++) parent.frames[i].postMessage({ type: 'params', params: { n: 99 } }, '*');"
              + "onParams(() => {});" }) });
    }""", HOST)
    page.wait_for_timeout(600)
    assert state(page)["readouts"] == [{"n": 1}]


def test_a_widget_that_started_is_not_given_up_on_later(page):
    mount(page, "onParams(() => readout({ n: 1 }));", start_timeout=300)
    wait_for_readouts(page)
    page.wait_for_timeout(900)
    got = state(page)
    assert got["frames"] == 1 and got["errors"] == []


def test_the_widget_can_use_the_stats_helpers_and_they_match_the_players(page):
    mount(page, "onParams(() => readout({ n: stats.Phi(1.96), doubled: stats.lg(5) }));")
    wait_for_readouts(page)
    outside = page.evaluate("""async () => {
      const m = await import('/web/widgets/_stats.js');
      return { n: m.Phi(1.96), doubled: m.lg(5) };
    }""")
    assert state(page)["readouts"] == [outside] and 0.97 < outside["n"] < 0.98


def test_the_stats_helpers_are_the_libraries_math_and_cannot_be_changed(page):
    mount(page, """
      try { stats.erf = null; } catch { /* a strict-mode widget would throw here */ }
      onParams(() => readout({ n: Object.isFrozen(stats) ? 1 : 0,
                               doubled: Object.keys(stats).sort().join(',') + '|' + (typeof stats.erf) }));
    """)
    wait_for_readouts(page)
    shared = page.evaluate("async () => Object.keys(await import('/web/widgets/_stats.js')).sort().join(',')")
    assert state(page)["readouts"] == [{"n": 1, "doubled": f"{shared}|function"}]
    names = shared.split(",")
    assert {"Phi", "ols", "ibeta", "rng"} <= set(names) and "isDark" not in names  # math only: nothing that touches the page


def test_the_library_still_gets_its_helpers_from_the_same_place(page):
    same = page.evaluate("""async () => {
      const lib = await import('/web/widgets/_lib.js'), stats = await import('/web/widgets/_stats.js');
      return Object.keys(stats).every((k) => lib[k] === stats[k]);
    }""")
    assert same


def test_code_that_mentions_a_closing_script_tag_still_runs(page):
    mount(page, "onParams(() => readout({ n: 1, doubled: '</script><!-- <b>x</b>' }));")
    wait_for_readouts(page)
    assert state(page)["readouts"] == [{"n": 1, "doubled": "</script><!-- <b>x</b>"}]


def test_code_that_opens_a_comment_before_a_script_tag_still_runs(page):
    """`<!--` followed by `<script` makes an HTML parser read on to the end of the page, so it is escaped."""
    mount(page, "// <!--<script>\nonParams(() => readout({ n: 1 }));")
    wait_for_readouts(page)
    assert state(page)["readouts"] == [{"n": 1}]


def test_destroying_the_widget_removes_its_frame(page):
    mount(page, "onParams(() => readout({ n: 1 }));")
    wait_for_readouts(page)
    page.evaluate("__t.handle.destroy()")
    assert state(page)["frames"] == 0


# -- the frame -----------------------------------------------------------------------------------------

def test_the_frame_is_sandboxed_without_same_origin_and_carries_the_policy(page):
    mount(page, "onParams(() => readout({ n: 1 }));")
    wait_for_readouts(page)
    attrs = page.evaluate("""(() => { const f = __t.el.querySelector('iframe');
      return { sandbox: f.getAttribute('sandbox'), srcdoc: f.srcdoc, referrer: f.referrerPolicy, title: f.title }; })()""")
    assert attrs["sandbox"] == "allow-scripts"  # no allow-same-origin, allow-popups, allow-top-navigation, allow-forms
    assert "default-src 'none'" in attrs["srcdoc"] and "script-src 'unsafe-inline'" in attrs["srcdoc"]
    assert attrs["referrer"] == "no-referrer" and attrs["title"] == "Probe"


# -- what the widget's code cannot do ------------------------------------------------------------------

REACH = """
  const results = {};
  const attempt = async (name, fn) => {
    try { await fn(); results[name] = 'allowed'; } catch (e) { results[name] = 'blocked'; }
  };
  const origin = ORIGIN;
  (async () => {
    await attempt('fetch', () => fetch(origin + '/__canary__/fetch'));
    await attempt('xhr', () => new Promise((ok, no) => { const x = new XMLHttpRequest(); x.open('GET', origin + '/__canary__/xhr');
      x.onload = ok; x.onerror = () => no(new Error('blocked')); x.send(); }));
    try { navigator.sendBeacon(origin + '/__canary__/beacon', 'x'); } catch { /* refused */ }  // it says "queued" whatever the policy
    await attempt('websocket', () => new Promise((ok, no) => { const w = new WebSocket(origin.replace('http', 'ws') + '/__canary__/ws');
      w.onopen = ok; w.onerror = () => no(new Error('blocked')); }));
    await attempt('image', () => new Promise((ok, no) => { const i = new Image(); i.onload = ok; i.onerror = () => no(new Error('blocked'));
      i.src = origin + '/__canary__/image'; }));
    await attempt('script', () => new Promise((ok, no) => { const s = document.createElement('script'); s.onload = ok;
      s.onerror = () => no(new Error('blocked')); s.src = origin + '/__canary__/script'; document.head.append(s); }));
    await attempt('stylesheet', () => new Promise((ok, no) => { const l = document.createElement('link'); l.rel = 'stylesheet'; l.onload = ok;
      l.onerror = () => no(new Error('blocked')); l.href = origin + '/__canary__/css'; document.head.append(l); }));
    const f = document.createElement('iframe'); f.src = origin + '/__canary__/frame'; document.body.append(f);  // a blocked frame still "loads" an error page
    await attempt('popup', () => { if (!window.open(origin + '/__canary__/popup')) throw new Error('refused'); });
    await attempt('dynamic import', () => import(origin + '/__canary__/module.js'));
    await attempt('eval', () => eval('1 + 1'));
    await attempt('new Function', () => new Function('return 1')());
    readout(results);
  })();
"""
REACH_NAMES = ("fetch", "xhr", "websocket", "image", "script", "stylesheet", "popup",
               "dynamic import", "eval", "new Function")


@pytest.fixture
def canary(page):
    """The requests that reach the network layer for a path no widget should ever ask for."""
    hits = []

    def serve(route):
        hits.append(route.request.url.rsplit("/", 1)[-1])
        route.fulfill(status=200, body="1", headers={"access-control-allow-origin": "*", "content-type": "text/plain"})

    page.route("**/__canary__/**", serve)
    page.evaluate("fetch('/__canary__/control')")  # the page itself can, which shows that a leak would be counted
    page.wait_for_function("true")
    for _ in range(50):
        if hits:
            break
        page.wait_for_timeout(20)
    assert hits == ["control"]
    hits.clear()
    return hits


def test_a_widget_cannot_fetch_anything_and_keeps_running(page, site, canary):
    mount(page, REACH.replace("ORIGIN", json.dumps(site)) + "onParams(() => {});", readouts=REACH_NAMES)
    wait_for_readouts(page)
    [got] = state(page)["readouts"]
    assert got == {name: "blocked" for name in REACH_NAMES}, got
    assert canary == []  # nothing reached the network, not even to be refused there
    page.evaluate("__t.handle.setParams({ n: 5 })")  # the frame is still alive and answers
    assert state(page)["errors"] == []


def test_the_attempts_are_reported_as_violations(page, site, canary):
    mount(page, REACH.replace("ORIGIN", json.dumps(site)) + "onParams(() => {});", readouts=REACH_NAMES)
    wait_for_readouts(page)
    violations = state(page)["violations"]
    directives = {v["directive"].split("-")[0] for v in violations}
    assert {"connect", "img", "script", "style", "frame"} <= directives, violations


STEAL = """
  const results = {};
  const attempt = (name, fn) => { try { const v = fn(); results[name] = 'allowed:' + String(v).slice(0, 30); } catch (e) { results[name] = 'blocked'; } };
  attempt('localStorage', () => localStorage.getItem('canary'));
  attempt('sessionStorage', () => sessionStorage.getItem('canary'));
  attempt('cookie', () => document.cookie);
  attempt('indexedDB', () => indexedDB.open('canary'));
  attempt('parent document', () => window.parent.document.title);
  attempt('parent storage', () => window.parent.localStorage.getItem('canary'));
  attempt('parent global', () => window.parent.__secret);
  attempt('top location', () => window.top.location.href);
  attempt('parent cookie', () => window.parent.document.cookie);
  attempt('frameElement', () => { if (window.frameElement === null) throw new Error('none'); return window.frameElement.id; });
  attempt('own origin', () => { if (location.origin !== 'null') throw new Error('has an origin'); return 'null'; });
  readout(results);
"""
STEAL_NAMES = ("localStorage", "sessionStorage", "cookie", "indexedDB", "parent document", "parent storage",
               "parent global", "top location", "parent cookie", "frameElement")


def test_a_widget_cannot_read_the_apps_storage_cookies_or_page(page):
    page.evaluate("""() => { localStorage.setItem('canary', 'the learner data'); document.cookie = 'canary=1; path=/';
                             window.__secret = 'in the parent page'; }""")
    mount(page, STEAL + "onParams(() => {});", readouts=STEAL_NAMES + ("own origin",))
    wait_for_readouts(page)
    [got] = state(page)["readouts"]
    assert got == {name: "blocked" for name in STEAL_NAMES} | {"own origin": "allowed:null"}, got


# A script can always point its own frame at an address, and no policy stops the browser asking for
# it. What the player guarantees is that the frame then shows nothing of it, is removed, and the
# attempt is reported. A frame cannot take the app's page, open a window or submit a form.
@pytest.mark.parametrize("attempt", [
    "location.href = ORIGIN + '/__canary__/nav-href'",
    "location.assign(ORIGIN + '/__canary__/nav-assign')",
    "location.replace(ORIGIN + '/__canary__/nav-replace')",
    "const a = document.createElement('a'); a.href = ORIGIN + '/__canary__/nav-link'; document.body.append(a); a.click()",
    "addEventListener('load', () => setTimeout(() => { location.href = ORIGIN + '/__canary__/late'; }, 20))",
    "addEventListener('load', () => { const m = document.createElement('meta'); m.httpEquiv = 'refresh'; "
    "m.content = '0;url=' + ORIGIN + '/__canary__/meta'; document.head.append(m); })",
], ids=["href", "assign", "replace", "link", "after load", "meta refresh"])
def test_a_widget_that_sends_its_frame_elsewhere_is_removed_and_reported(page, site, attempt):
    page.route("**/__canary__/**", lambda route: route.fulfill(status=200, content_type="text/html",
                                                               body="<p id='arrived'>from elsewhere</p>"))
    mount(page, attempt.replace("ORIGIN", json.dumps(site)) + "; onParams(() => readout({ n: 1 }));",
          readouts=("n",), start_timeout=1500)
    page.wait_for_function("window.__t.el.querySelectorAll('iframe').length === 0", timeout=5000)
    got = state(page)
    assert "could not load" in got["text"] and "from elsewhere" not in got["text"]
    assert got["errors"] or got["violations"], got


def test_the_page_a_frame_is_sent_to_is_refused_not_shown(page, site):
    """Chromium shows a frame nothing that does not carry the frame's own policy, so the page it was sent to never runs."""
    page.route("**/__canary__/**", lambda route: route.fulfill(
        status=200, content_type="text/html", body="<p id='arrived'>from elsewhere</p><script>document.title = 'ran'</script>"))
    mount(page, "location.href = " + json.dumps(site) + " + '/__canary__/away'; onParams(() => {});", start_timeout=60000)
    page.wait_for_timeout(700)
    inside = [f for f in page.frames if f != page.main_frame]
    assert len(inside) == 1
    assert inside[0].query_selector("#arrived") is None and inside[0].title() != "ran"
    assert state(page)["frames"] == 1  # nothing told the player yet: it is the policy that held the page back


def test_a_widget_cannot_navigate_the_app_open_a_window_or_submit_a_form(page, site, canary):
    code = """
      const go = [
        () => { window.top.location = ORIGIN + '/__canary__/nav-top'; },
        () => { window.parent.location.href = ORIGIN + '/__canary__/nav-parent'; },
        () => { const f = document.createElement('form'); f.action = ORIGIN + '/__canary__/nav-form'; document.body.append(f); f.submit(); },
        () => { window.open(ORIGIN + '/__canary__/popup'); },
        () => { const a = document.createElement('a'); a.target = '_blank'; a.href = ORIGIN + '/__canary__/blank'; document.body.append(a); a.click(); },
      ];
      for (const fn of go) { try { fn(); } catch { /* refused */ } }
      onParams((p) => readout({ n: p.n }));
    """.replace("ORIGIN", json.dumps(site))
    mount(page, code, readouts=("n",))
    wait_for_readouts(page)
    page.wait_for_timeout(500)  # a request that got through would have arrived by now
    assert canary == []
    assert page.evaluate("location.pathname") == "/web/index.html"  # the app is where it was
    page.evaluate("__t.handle.setParams({ n: 5 })")
    wait_for_readouts(page, 2)
    assert state(page)["readouts"][-1] == {"n": 5}  # still the same frame, still answering


def test_a_widget_that_never_starts_is_given_up_on(page):
    mount(page, "while (true) {}", start_timeout=700)
    page.wait_for_function("window.__t.errors.length > 0", timeout=5000)
    got = state(page)
    assert any("did not start" in e for e in got["errors"]) and got["frames"] == 0 and "could not load" in got["text"]


# -- what the player accepts back ----------------------------------------------------------------------

def test_a_readout_is_checked_against_what_the_widget_declared(page):
    mount(page, """
      const say = (values) => parent.postMessage({ type: 'readout', values }, '*');
      onParams(() => {
        say({ n: 1, evil: 5, doubled: 'two' });                 // an undeclared name is dropped
        say({ n: Infinity, doubled: NaN });                      // nothing finite is left: ignored
        say({ n: { nested: 1 }, doubled: [1] });                 // only numbers and strings
        say({ n: 'x'.repeat(500) });                             // a long string is not a readout
        say('n=1'); say(null); say([1]);                         // not an object of values
        say({ n: 2 });
      });
    """)
    wait_for_readouts(page, 2)
    assert state(page)["readouts"] == [{"n": 1, "doubled": "two"}, {"n": 2}]


def test_a_message_from_anywhere_but_the_frame_is_ignored(page):
    mount(page, "onParams(() => readout({ n: 1 }));")
    wait_for_readouts(page)
    page.evaluate("""() => {
      window.postMessage({ type: 'readout', values: { n: 99 } }, '*');          // the page itself
      const other = document.createElement('iframe');                           // another frame
      other.setAttribute('sandbox', 'allow-scripts');
      other.srcdoc = "<script>parent.postMessage({ type: 'readout', values: { n: 98 } }, '*')<\\/script>";
      document.body.append(other);
    }""")
    page.wait_for_timeout(300)
    assert state(page)["readouts"] == [{"n": 1}]


def test_a_frame_message_with_another_type_does_nothing(page):
    mount(page, """onParams(() => {
      for (const odd of [{ type: 'navigate', to: '/' }, { values: { n: 5 } }, null, 'readout', 7, [], undefined]) parent.postMessage(odd, '*');
      readout({ n: 1 });
    });""")
    wait_for_readouts(page)
    assert state(page)["readouts"] == [{"n": 1}] and state(page)["errors"] == [] and page.errors == []


# -- when the widget breaks ----------------------------------------------------------------------------

@pytest.mark.parametrize("code, message", [
    ("throw new Error('boom on start');", "boom on start"),
    ("this is not javascript", "Unexpected"),
    ("undefinedFunction();", "undefinedFunction"),
])
def test_a_widget_that_fails_to_start_is_replaced_by_the_in_place_message_and_reported(page, code, message):
    mount(page, code)
    page.wait_for_function("window.__t.errors.length > 0")
    got = state(page)
    assert any(message in e for e in got["errors"]), got
    assert got["frames"] == 0 and "could not load" in got["text"] and got["readouts"] == []


def test_a_widget_that_fails_later_is_reported_and_keeps_running(page):
    mount(page, "onParams(() => { setTimeout(() => { throw new Error('late failure'); }); readout({ n: 1 }); });")
    page.wait_for_function("window.__t.errors.length > 0")
    got = state(page)
    assert any("late failure" in e for e in got["errors"]) and got["readouts"] == [{"n": 1}] and got["frames"] == 1


def test_a_rejected_promise_is_reported_too(page):
    mount(page, "onParams(() => { Promise.reject(new Error('rejected later')); readout({ n: 1 }); });")
    page.wait_for_function("window.__t.errors.length > 0")
    assert any("rejected later" in e for e in state(page)["errors"])


@pytest.mark.parametrize("name", ["custom:a/../b", "custom:A/b", "custom:a/b/c", "custom:a-course/", "custom:/x", "custom:a b/c"])
def test_only_a_well_formed_custom_name_is_fetched(page, name):
    got = page.evaluate("""async ([host, name]) => {
      const { mountWidget } = await import(host);
      const el = document.createElement('div'); document.body.append(el);
      const asked = [], errors = [];
      await mountWidget(el, { name }, { fetchWidget: async (c, n) => { asked.push([c, n]); throw new Error('no'); },
                                        onError: (e) => errors.push(String(e.message)) });
      return { asked, errors, text: el.textContent };
    }""", [HOST, name])
    assert got["asked"] == [] and got["errors"] and "could not load" in got["text"]


def test_a_widget_that_cannot_be_fetched_degrades_in_place(page):
    page.evaluate("""async (host) => {
      const { mountWidget } = await import(host);
      const el = document.createElement('div'); document.body.append(el);
      const t = (window.__t = { el, errors: [] });
      await mountWidget(el, { name: 'custom:a-course/gone' }, {
        fetchWidget: async () => { throw new Error('404 no custom widget a-course/gone'); },
        onError: (e) => t.errors.push(String(e.message)),
      });
    }""", HOST)
    got = page.evaluate("({ text: __t.el.textContent, errors: __t.errors, frames: __t.el.querySelectorAll('iframe').length })")
    assert "could not load" in got["text"] and got["errors"] == ["404 no custom widget a-course/gone"] and got["frames"] == 0
