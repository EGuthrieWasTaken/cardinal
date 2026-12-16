"""Task 6.2: the imported lessons against the prototype pages they came from (the M0 gate).

Every card is compared with the prototype's own card, using the prototype page itself as the reference:

* the cards, chapters and quiz questions are the same, in the same order;
* every text field has the same words, the same TeX and the same lists, tables and emphasis once rendered;
* every answer, option order and numeric tolerance is the same;
* every widget starts in the same state as the prototype's (text, sliders, buttons, shapes drawn);
* every try-it goal is met by the same controls in both, and along a sweep of each slider the prototype's
  own `check` and the card's target agree at every position.
"""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

import pytest
from test_import_solutions import ALL, SET_RANGE, SOLUTIONS, open_lesson

ROOT = Path(__file__).resolve().parents[2]
LESSONS = ROOT / "web" / "lessons"
PROTOTYPES = ROOT / "tools" / "prototype"
PAGES = {
    "probability/seeing-distributions.json": "Seeing distributions.html",
    "probability/joint-sums-and-limits.json": "Joint, sums and limits.html",
    "probability/conditioning-layer-by-layer.json": "Conditioning, layer by layer.html",
    "regression/regression-you-can-push.json": "Regression you can push.html",
}
QUIZ_CHAPTER = "final-quiz"

STUB = "window.renderMathInElement=function(){};"
# The prototype's own data, without its functions.
PROTO_DATA = """() => {
  const P = window.__P;
  const plain = (v) => JSON.parse(JSON.stringify(v, (k, x) => (typeof x === 'function' ? undefined : x)));
  return { cards: plain(P.C), quiz: plain(P.QZ), about: plain(P.ABOUT),
           dist: Object.fromEntries(Object.entries(P.DIST).map(([k, d]) => [k, { n: d.n, tx: d.tx }])) };
}"""
# The prototype's whole script sits in a block, so its names are not reachable. This exposes the ones the checks use.
EXPOSE = ("window.__P={C,render,get S(){return S},QZ:typeof QZ!=='undefined'?QZ:[],"
          "ABOUT:typeof ABOUT!=='undefined'?ABOUT:{},DIST:typeof DIST!=='undefined'?DIST:{}};")
MARKER = "\nrender();\nlet lw=0;"

# Compare two renderings: the words (whitespace aside), the TeX sources, and the shape of the markup.
COMPARE = """async (pairs) => {
  const { renderText, scanTex } = await import('/web/js/text.js');
  const holders = (s) => {
    const tex = []; let out = '', pos = 0;
    for (const sp of scanTex(s)) { out += s.slice(pos, sp.start) + `\\u27e6${tex.length}\\u27e7`; tex.push(s.slice(sp.start, sp.end).replace(/</g, '\\\\lt ').replace(/\\s+/g, ' ')); pos = sp.end; }
    return { out: out + s.slice(pos), tex };
  };
  const TAGS = ['ul', 'ol', 'li', 'table', 'tr', 'th', 'td', 'pre', 'br', 'strong', 'em', 'code'];
  const shape = (root) => {
    const o = {};
    for (const t of TAGS) o[t] = root.querySelectorAll(t === 'strong' ? 'strong, b' : t === 'em' ? 'em, i' : t).length;
    o.eg = root.querySelectorAll('.eg').length;
    return o;
  };
  const words = (s) => s.replace(/\\s+/g, '');
  return pairs.map(({ label, html, md, kind }) => {
    const t = document.createElement('template');
    t.innerHTML = html;
    t.content.querySelectorAll('sup').forEach((s) => s.replaceWith(`\\\\(^{${s.textContent}}\\\\)`));
    const holdP = holders(t.content.textContent);
    const holdM = holders(md);
    const box = document.createElement('div');
    box.innerHTML = renderText(holdM.out, kind === 'inline' ? { inlineOnly: true } : {});
    return { label, words: [words(holdP.out), words(box.textContent)], tex: [holdP.tex, holdM.tex],
             shape: [shape(t.content), shape(box)] };
  });
}"""

# What a widget looks like when it first appears. TeX is compared by its source: the prototype page leaves it
# raw (its auto-render is stubbed here), the player has typeset it (KaTeX keeps the source in an annotation).
FEATURES = """(el) => {
  const q = (s) => [...el.querySelectorAll(s)];
  const clone = el.cloneNode(true);
  const tex = [];
  clone.querySelectorAll('.katex').forEach((k) => {
    const a = k.querySelector('annotation[encoding="application/x-tex"]');
    tex.push(a ? a.textContent.replace(/\\s+/g, ' ').trim() : '?');
    k.replaceWith('\\u27e6\\u27e7');
  });
  const words = clone.textContent.replace(/\\\\\\((.+?)\\\\\\)|\\\\\\[(.+?)\\\\\\]/gs, (m, a, b) => {
    tex.push((a ?? b).replace(/\\s+/g, ' ').trim());
    return '\\u27e6\\u27e7';
  }).replace(/\\s+/g, '');
  return {
    words, tex,
    ranges: q('input[type=range]').map((e) => [e.min, e.max, e.step, e.value]),
    buttons: q('button').map((e) => e.textContent.trim()),
    drawn: Object.fromEntries(['svg', 'canvas', 'path', 'circle', 'rect', 'line', 'tr'].map((t) => [t, q(t).length])),
  };
}"""


# Some widgets draw random samples when they appear. Both pages get the same generator, restarted before each card.
SEEDED = """(() => { let s = 1; window.__seed = (v) => { s = v; };
  Math.random = () => { s |= 0; s = (s + 0x6D2B79F5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; })()"""


def proto_url(site, name):
    return f"{site}/tools/prototype/{quote(name)}"


@pytest.fixture
def prototype(new_page, site):
    """Open a prototype page (no network: KaTeX auto-render is stubbed, fonts and styles dropped)."""

    def open_(name):
        page = new_page()
        page.add_init_script(SEEDED)

        def route(r):
            url = r.request.url
            if url.startswith(site):
                return r.continue_()
            if url.endswith(".js"):
                return r.fulfill(status=200, content_type="text/javascript", body=STUB)
            if url.endswith(".css") or "fonts.googleapis" in url:
                return r.fulfill(status=200, content_type="text/css", body="")
            return r.abort()

        def own_page(r):
            source = (PROTOTYPES / name).read_text(encoding="utf-8")
            assert source.count(MARKER) == 1, "the prototype page changed shape"
            r.fulfill(status=200, content_type="text/html", body=source.replace(MARKER, "\n" + EXPOSE + MARKER))

        page.route("**/*", route)
        page.route(proto_url(site, name), own_page)
        page.goto(proto_url(site, name))
        page.wait_for_function("window.__P")
        return page

    return open_


def lesson_of(rel):
    return json.loads((LESSONS / rel).read_text(encoding="utf-8"))


def flow_and_quiz(rel):
    lesson = lesson_of(rel)
    flow, quiz = [], []
    for ch in lesson["chapters"]:
        (quiz if ch["id"] == QUIZ_CHAPTER else flow).extend((ch, c) for c in ch["cards"])
    return lesson, flow, quiz


def prototype_flow(data):
    """The prototype's cards that became lesson cards, in order (not its quiz, results page or quiz introduction)."""
    return [c for c in data["cards"] if c["t"] not in ("quiz", "results") and c.get("ch") != "Final quiz"]


@pytest.fixture
def app(new_page, site):
    page = new_page()
    page.goto(f"{site}/web/index.html?test=1")
    page.wait_for_function("window.__cardinal")
    return page


def tolerance(c):
    return c["tol"] if "tol" in c else max(0.006, abs(c["a"]) * 0.005)


@pytest.mark.parametrize("rel", PAGES)
def test_cards_chapters_and_quiz_questions_are_the_same_in_the_same_order(prototype, rel):
    data = prototype(PAGES[rel]).evaluate(PROTO_DATA)
    lesson, flow, quiz = flow_and_quiz(rel)
    cards = prototype_flow(data)
    assert len(flow) == len(cards)
    kinds = {"concept": "concept", "poke": "try-it", "q": "multiple-choice"}
    for c, (_ch, mine) in zip(cards, flow):
        want = "numeric" if c.get("num") else kinds[c["t"]]
        assert mine["type"] == want, (c.get("title") or c.get("q") or c.get("dist"), mine["id"])
    # chapters: the same names, in order of first appearance, holding the same number of cards
    names = list(dict.fromkeys(c["ch"] for c in cards))
    sizes = [sum(1 for c in cards if c["ch"] == n) for n in names]
    shipped = [(ch["title"], len(ch["cards"])) for ch in lesson["chapters"] if ch["id"] != QUIZ_CHAPTER]
    assert [n for n, _ in shipped] == names and [s for _, s in shipped] == sizes
    # the quiz: the prototype's separate list, and the copies of it in its card list
    assert len(quiz) == len(data["quiz"]) == sum(1 for c in data["cards"] if c["t"] == "quiz")
    for q, (_ch, mine) in zip(data["quiz"], quiz):
        assert mine["type"] == "multiple-choice" and mine["tags"] == ["quiz"] and mine["correct"] == q[2]
    for q, c in zip(data["quiz"], [c for c in data["cards"] if c["t"] == "quiz"]):
        assert (q[0], q[1], q[2], q[3]) == (c["q"], c["opts"], c["a"], c["why"])


@pytest.mark.parametrize("rel", PAGES)
def test_answers_options_and_tolerances_are_the_same(prototype, rel):
    data = prototype(PAGES[rel]).evaluate(PROTO_DATA)
    _lesson, flow, quiz = flow_and_quiz(rel)
    questions = [c for c in prototype_flow(data) if c["t"] == "q"]
    mine = [c for _ch, c in flow if c["type"] in ("multiple-choice", "numeric")]
    assert len(questions) == len(mine) and questions
    for p, m in zip(questions, mine):
        if p.get("num"):
            assert m["type"] == "numeric" and m["answer"] == p["a"]
            assert m["tolerance"] == {"value": tolerance(p), "kind": "absolute"}
            assert "options" not in m
        else:
            assert m["correct"] == p["a"] and len(m["options"]) == len(p["opts"])
        assert ("widget" in m) == bool(p.get("mixed")), m["id"]
    for z, (_ch, m) in zip(data["quiz"], quiz):
        assert m["correct"] == z[2] and len(m["options"]) == len(z[1])


@pytest.mark.parametrize("rel", PAGES)
def test_every_text_field_says_the_same_thing(prototype, app, rel):
    data = prototype(PAGES[rel]).evaluate(PROTO_DATA)
    _lesson, flow, quiz = flow_and_quiz(rel)
    pairs = []

    def add(label, html, md, kind="block"):
        pairs.append({"label": label, "html": html, "md": md, "kind": kind})

    for p, (_ch, m) in zip(prototype_flow(data), flow):
        label = m["id"]
        if p["t"] == "concept" and p.get("dist"):
            a, d = data["about"][p["dist"]], data["dist"][p["dist"]]
            # The prototype builds this card from its tables (render(), a "concept" with a "dist"). It sets the
            # formula inline, in a panel; the format's formula panel is display TeX alone in a paragraph, so
            # the same TeX is expected between \[ and \] (the one intended difference, noted in the M0 gate).
            html = (f"<p><b>{a[0]}</b></p><ul>{''.join(f'<li><b>{s}</b>: {t}</li>' for s, t in a[1])}</ul>"
                    f"<div class=\"eg\"><b>Example.</b> {a[2]}</div>\\[{d['tx']}\\]")
            add(label + " title", d["n"], m["title"], "inline")
            add(label + " body", html, m["body"])
        elif p["t"] == "concept":
            add(label + " title", p["title"], m["title"], "inline")
            add(label + " body", p["body"], m["body"])
        elif p["t"] == "poke":
            add(label + " title", p["title"], m["title"], "inline")
            add(label + " goal", p["goal"], m["prompt"], "inline")
            add(label + " after", p["after"], m["reveal"])
            assert m["body"] == ""
        else:
            add(label + " question", p["q"], m["title"], "inline")
            add(label + " why", p["why"], m["explanation"])
            for j, o in enumerate(p.get("opts") or []):
                add(f"{label} option {j}", o, m["options"][j]["text"], "inline")
    for z, (_ch, m) in zip(data["quiz"], quiz):
        add(m["id"] + " question", z[0], m["title"], "inline")
        add(m["id"] + " why", z[3], m["explanation"])
        for j, o in enumerate(z[1]):
            add(f"{m['id']} option {j}", o, m["options"][j]["text"], "inline")
    results = app.evaluate(COMPARE, pairs)
    assert len(results) == len(pairs) > 20
    bad = []
    for r in results:
        if r["words"][0] != r["words"][1]:
            bad.append((r["label"], "words", r["words"]))
        if r["tex"][0] != r["tex"][1]:
            bad.append((r["label"], "tex", r["tex"]))
        if r["shape"][0] != r["shape"][1]:
            bad.append((r["label"], "markup", r["shape"]))
    assert bad == [], json.dumps(bad[:3], ensure_ascii=False, indent=1)


@pytest.mark.parametrize("rel", PAGES)
def test_every_widget_starts_as_the_prototypes_does(prototype, new_page, site, rel):
    proto = prototype(PAGES[rel])
    data = proto.evaluate(PROTO_DATA)
    _lesson, flow, _quiz = flow_and_quiz(rel)
    app = new_page()
    app.add_init_script(SEEDED)
    open_lesson(app, site, rel)
    checked = 0
    for i, (p, (_ch, m)) in enumerate(zip(prototype_flow(data), flow)):
        has_proto_widget = proto.evaluate("(i) => !!(__P.C[i].w || __P.C[i].fig || __P.C[i].mixed)", data["cards"].index(p))
        assert has_proto_widget == bool(m.get("widget")), m["id"]
        if not has_proto_widget:
            continue
        proto.evaluate("(i) => { __seed(7); __P.S.i = i; __P.render(); }", data["cards"].index(p))
        want = proto.evaluate(FEATURES, proto.query_selector("#wid"))
        assert app.evaluate("(id) => { __seed(7); return window.__cardinal.player.goToCard(id); }", m["id"])
        app.wait_for_selector(".widget svg, .widget canvas, .widget table, .widget .read, .widget input, .widget button")
        app.wait_for_timeout(120)
        got = app.evaluate(FEATURES, app.query_selector(".widget"))
        assert got == want, m["id"]
        checked += 1
    assert checked >= 3


# ---- goals -----------------------------------------------------------------------------------------------

HIT = "document.querySelector('#after') && !document.querySelector('#after').hidden"
SWEEP_ONLY_RANGES = {cid for cid, steps in SOLUTIONS.items() if steps and all(s[0] == "range" for s in steps)}


def proto_index(proto, rel, card_id):
    """Position of a try-it card in the prototype's own list: the same n-th poke."""
    pokes = [i for i, c in enumerate(proto.evaluate("() => __P.C.map((c) => c.t)")) if c == "poke"]
    mine = [cid for r, cid in ALL if r == rel]
    return pokes[mine.index(card_id)]


def run_on_prototype(page, step):
    """A solution step on the prototype's own widget (the same sliders, buttons and table rows)."""
    kind = step[0]
    if kind == "range":
        page.evaluate(SET_RANGE.replace(".widget", "#wid"), [step[1], step[2]])
    elif kind == "click":
        page.locator("#wid button", has_text=step[1]).first.click()
    elif kind == "rows":
        page.locator("#wid tr").nth(step[1] + 1).click()  # the header row comes first
    else:
        raise AssertionError(step)


POINTER_FREE = [(rel, cid) for rel, cid in ALL if all(s[0] in ("range", "click", "rows") for s in SOLUTIONS[cid])]


@pytest.mark.parametrize("rel,card_id", POINTER_FREE, ids=[c for _r, c in POINTER_FREE])
def test_the_prototype_also_calls_the_same_controls_a_success(prototype, rel, card_id):
    proto = prototype(PAGES[rel])
    i = proto_index(proto, rel, card_id)
    proto.evaluate("(i) => { __P.S.i = i; __P.render(); }", i)
    assert proto.evaluate("!document.querySelector('#after').hidden") is False, "unsolved on arrival"
    for step in SOLUTIONS[card_id]:
        run_on_prototype(proto, step)
    assert proto.evaluate(HIT), "the prototype does not accept what the imported card accepts"


SWEEPS = [(rel, cid) for rel, cid in ALL if cid in SWEEP_ONLY_RANGES]

@pytest.mark.parametrize("rel,card_id", SWEEPS, ids=[c for _r, c in SWEEPS])
def test_along_every_slider_the_prototypes_check_and_the_cards_target_agree(prototype, new_page, site, rel, card_id):
    proto = prototype(PAGES[rel])
    i = proto_index(proto, rel, card_id)
    # the prototype's own verdict at the current state, without the latch it keeps once solved
    proto.evaluate("""(i) => { window.__hit = null; const c = __P.C[i], f = c.check; c.check = (s) => (window.__hit = !!f(s)); __P.S.i = i; __P.render(); }""", i)
    app = new_page()
    open_lesson(app, site, rel)
    assert app.evaluate("(id) => window.__cardinal.player.goToCard(id)", card_id)
    app.wait_for_selector(".widget input[type=range]")
    app.wait_for_timeout(120)
    target = next(m["target"] for _ch, m in flow_and_quiz(rel)[1] if m["id"] == card_id)
    now = "async (t) => { const { targetMet } = await import('/web/js/targets.js'); return targetMet(window.__cardinal.player.lastReadout, t); }"
    ranges = app.evaluate("() => [...document.querySelectorAll('.widget input[type=range]')].map((e) => [+e.min, +e.max, +e.step])")
    solution = {s[1]: s[2] for s in SOLUTIONS[card_id]}
    disagreements, samples = [], 0
    for k, (lo, hi, st) in enumerate(ranges):
        # the other sliders sit where the solution puts them (or where they started)
        for j, v in solution.items():
            proto.evaluate(SET_RANGE.replace(".widget", "#wid"), [j, v])
            app.evaluate(SET_RANGE, [j, v])
        n = max(1, round((hi - lo) / st))
        stride = max(1, n // 120)
        for step_no in list(range(0, n + 1, stride)) + [n]:
            v = round(lo + step_no * st, 6)
            proto.evaluate(SET_RANGE.replace(".widget", "#wid"), [k, v])
            app.evaluate(SET_RANGE, [k, v])
            a, b = proto.evaluate("window.__hit"), app.evaluate(now, target)
            samples += 1
            if a != b:
                disagreements.append((k, v, "prototype" if a else "card"))
    assert samples > 10
    assert disagreements == [], f"first differences (slider, value, who accepts): {disagreements[:5]} of {len(disagreements)}"


# ---- goals that are reached by pointing at the widget ----------------------------------------------------
# Both pages get the same mouse positions, converted the way the widget converts them back (the pointer code is
# the prototype's own), and the prototype's check is compared with the card's target at each one.

CLICK_CARDS = {
    "reading-a-distribution-match-a-bar-to-its-jump": "cursor",
    "continuous-families-the-97-5th-percentile": "cursor",
    "two-variables-at-once-slice-the-density": "slice",
    "two-variables-at-once-a-formula-that-factors-a-support-that": "slice",
    "two-variables-at-once-uncorrelated-yet-dependent": "slice",
    "conditional-read-off-e-x-y-y": "slice",
    "leverage-and-influence-high-leverage-alone-isn-t-influence": "plane",
    "leverage-and-influence-an-outlier-that-doesn-t-matter": "plane",
    "anova-and-ancova-make-it-additive": "drag",
}
TARGET_ELEMENT = {"cursor": "svg", "slice": "canvas", "plane": "svg", "drag": "svg"}


def positions(kind, box):
    """Mouse positions to try, in order, for a widget element with this bounding box."""
    x0, y0, w = box["x"], box["y"], box["width"]
    steps = lambda n: [i / n for i in range(n + 1)]  # noqa: E731
    if kind == "cursor":
        return [(x0 + 40 + f * (w - 54), y0 + 60) for f in steps(80)]
    if kind == "slice":
        up = [(x0 + w / 2, y0 + 6 + (1 - f) * (w - 36)) for f in steps(60)]
        return up + up[::-1]
    if kind == "plane":
        return [(x0 + 40 + fx * (w - 54), y0 + 225 - fy * 218) for fy in steps(14) for fx in steps(14)]
    return [(0, y0 + f * 250) for f in steps(50)]  # drag: only the height matters


def point(page, host, kind, x, y):
    if kind != "drag":
        page.mouse.click(x, y)
        return
    box = page.locator(f'{host} circle[data-i="1"][data-j="2"]').bounding_box()
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(cx, cy)
    page.mouse.down()
    page.mouse.move(cx, y, steps=3)
    page.mouse.up()


@pytest.mark.parametrize("card_id", list(CLICK_CARDS))
def test_pointing_at_the_widget_the_prototypes_check_and_the_cards_target_agree(prototype, new_page, site, card_id):
    rel = next(r for r, c in ALL if c == card_id)
    kind = CLICK_CARDS[card_id]
    proto = prototype(PAGES[rel])
    i = proto_index(proto, rel, card_id)
    proto.evaluate("""(i) => { window.__hit = null; const c = __P.C[i], f = c.check; c.check = (s) => (window.__hit = !!f(s)); __P.S.i = i; __P.render(); }""", i)
    app = new_page()
    open_lesson(app, site, rel)
    assert app.evaluate("(id) => window.__cardinal.player.goToCard(id)", card_id)
    app.wait_for_selector(".widget svg, .widget canvas")
    app.wait_for_timeout(120)
    target = next(m["target"] for _ch, m in flow_and_quiz(rel)[1] if m["id"] == card_id)
    now = "async (t) => { const { targetMet } = await import('/web/js/targets.js'); return targetMet(window.__cardinal.player.lastReadout, t); }"
    element = TARGET_ELEMENT[kind]

    def boxes():
        return proto.locator(f"#wid {element}").first.bounding_box(), app.locator(f".widget {element}").first.bounding_box()

    seen = {True: 0, False: 0}
    disagreements = []
    for n in range(len(positions(kind, boxes()[0]))):
        # Measure again before every click. Reaching the goal adds a line of text to a card (the player's
        # "✓ You got there.", the prototype's "Done") and, depending on the fonts and the width, that
        # wraps and pushes the widget down. A position worked out beforehand would then land elsewhere,
        # on one page and not the other.
        box_p, box_a = boxes()
        (px, py), (ax, ay) = positions(kind, box_p)[n], positions(kind, box_a)[n]
        point(proto, "#wid", kind, px, py)
        point(app, ".widget", kind, ax, ay)
        a, b = proto.evaluate("window.__hit"), app.evaluate(now, target)
        seen[b] += 1
        if a != b:
            disagreements.append((round(px), round(py), "prototype" if a else "card"))
    assert seen[True] > 0 and seen[False] > 0, f"the sweep should both meet and miss the goal: {seen}"
    assert disagreements == [], f"first differences: {disagreements[:5]} of {len(disagreements)}"
