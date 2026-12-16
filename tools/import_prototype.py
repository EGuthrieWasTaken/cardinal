#!/usr/bin/env python3
"""One-off importer: the four finals prototype pages -> Cardinal lesson JSON.

Each prototype page is a single HTML file whose cards are a JavaScript array
(`C`), plus a separate array of final-quiz questions (`QZ`) and a set of
`mount*` widget functions. The importer loads each page in headless Chromium
with the `mount*` functions rebound to recorders, reads the arrays, and maps
them to the lesson format:

* card text (HTML) becomes the Markdown subset the player renders, TeX untouched;
* `concept` -> concept, `poke` -> try-it (`goal` is the prompt, `after` the reveal,
  `check` becomes a target over the widget's readout), `q` -> multiple-choice or
  numeric, quiz questions -> multiple-choice cards tagged `quiz`;
* widget calls become a library widget name and parameters;
* the prototype records no sources, so every card is imported with `added: true`
  until a course's sources are registered;
* ids are derived once from chapter and title, and are never rederived.

Kept for reference: it is not part of the product. The `check` functions of the
try-it cards were translated by hand (TARGETS below), because they are code.

Usage:  python tools/import_prototype.py [--out web/lessons]
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cardinal.content import write_lesson  # noqa: E402
from cardinal.validation.textfields import scan_tex  # noqa: E402

PROTOTYPE = ROOT / "tools" / "prototype"

# ---------------------------------------------------------------------------------------------------------------
# What each page becomes.

PAGES = {
    "Seeing distributions": dict(course="probability", lesson="seeing-distributions"),
    "Joint, sums and limits": dict(course="probability", lesson="joint-sums-and-limits"),
    "Conditioning, layer by layer": dict(course="probability", lesson="conditioning-layer-by-layer"),
    "Regression you can push": dict(course="regression", lesson="regression-you-can-push"),
}
# Capitalised words the lessons use without spelling out: the course's own vocabulary (CDF, OLS, ANOVA ...), and a
# few capitalised words that only look like acronyms to the validator (NOT, OFF, XY, the SAS keywords MODEL and PROC).
COURSES = {
    "probability": dict(id="probability", title="Probability", acronyms=sorted(
        "CAS CDF CLT EFG FALSE NOT OFF ON SD T7 XY".split())),
    "regression": dict(id="regression", title="Regression", acronyms=sorted(
        "A1 A2 AIC ANCOVA ANOVA BLUE CI DF DFBETAS DFFITS GLM II III LINES LR LRT LSD MLE MODEL MS MSE MSTR NLIN NOT NY "
        "OLS PRESS PROC SAS SBC SE SS SSE SSR SSTO SSTR VARCOMP VIF WLS".split())),
}
QUIZ_CHAPTER = "Final quiz"

FAMILIES = {"bern": "bernoulli", "bin": "binomial", "pois": "poisson", "geom": "geometric",
            "nbin": "negative-binomial", "hyp": "hypergeometric", "unif": "uniform", "norm": "normal",
            "expo": "exponential", "gam": "gamma", "beta": "beta"}
SHAPES = {"xy": "x-plus-y", "tri": "triangle", "ross": "exponential-given-y", "bvn": "bivariate-normal", "disk": "disk"}
CASES = {"uu": "uniform-plus-uniform", "u14": "uniform-plus-wide-uniform", "ee": "exponential-plus-exponential"}
CONTROLS = {"means": "means", "spreads": "spreads", "w3": "weight-group-3"}

# The prototype's `check(state)` functions, translated into predicates over the widget's readout.
# Keyed by (page, card title). Each entry notes the original check.
def gte(v): return {"gte": v}
def gt(v): return {"gt": v}
def lte(v): return {"lte": v}
def lt(v): return {"lt": v}
def near(v, tol): return {"eq": v, "tol": tol}
ONE = {"eq": 1}

TARGETS = {
    # Conditioning, layer by layer
    ("Conditioning, layer by layer", "Weights pull the average"): {"w3": gte(0.6)},                       # s.w[2]>=.6
    ("Conditioning, layer by layer", "Build E[XY] step by step"):                                        # all three steps seen and y moved
        {"seen_1": ONE, "seen_2": ONE, "seen_3": ONE, "moved": ONE},
    ("Conditioning, layer by layer", "Kill the between part"): {"between_var": lt(0.01)},                 # s.VE<.01
    ("Conditioning, layer by layer", "Kill the within part"): {"within_var": lt(0.001)},                  # s.EV<.001
    # Joint, sums and limits
    ("Joint, sums and limits", "Rows tell different stories"): {"seen_row_0": ONE, "seen_row_1": ONE},
    ("Joint, sums and limits", "Slice the density"): {"visited_low": ONE, "visited_high": ONE},          # s.vis.lo&&s.vis.hi
    ("Joint, sums and limits", "Collapse, then balance"): {"seen_1": ONE, "seen_2": ONE, "seen_3": ONE},
    ("Joint, sums and limits", "A formula that factors, a support that doesn't"): {"y": gte(0.5)},     # s.y>=.5
    ("Joint, sums and limits", "Uncorrelated, yet dependent"): {"y": gt(0.85)},                          # s.y>.85
    ("Joint, sums and limits", "Read off E[X | Y = y]"): {"y": near(2, 0.08)},                          # |s.y-2|<.08
    ("Joint, sums and limits", "Regression line of a bivariate normal"): {"rho": near(0.8, 0.01)},     # |s.rho-.8|<.01
    ("Joint, sums and limits", "Two uniforms make a triangle"): {"a": near(1, 0.03)},                   # |s.a-1|<.03
    ("Joint, sums and limits", "A trapezoid"): {"a": near(-1, 0.05)},                                   # |s.a+1|<.05
    ("Joint, sums and limits", "Exp + Exp"): {"a": near(1, 0.05)},                                      # |s.a-1|<.05
    ("Joint, sums and limits", "Signed votes"): {"shape": {"eq": "sq"}},                                 # s.k==='sq'
    ("Joint, sums and limits", "The train example"): {"lambda_t": gt(6)},                                # s.ve>s.ev  <=>  lambda*T > 6
    ("Joint, sums and limits", "Watch the central limit theorem work"): {"population": {"eq": 2}, "n": gte(60)},
    # Regression you can push
    ("Regression you can push", "High leverage alone isn't influence"): {"cooks_vs_cutoff": gt(1)},     # s.D>s.dcut
    ("Regression you can push", "An outlier that doesn't matter"):                                       # |s.t|>s.tcut && s.D<s.dcut
        {"t_vs_cutoff": gt(1), "cooks_vs_cutoff": lt(1)},
    ("Regression you can push", "Overlapping predictors"): {"vif": gt(10)},                              # s.VIF>10
    ("Regression you can push", "Make it additive"): {"max_interaction": lte(0.25)},                     # s.maxab<=.25
    ("Regression you can push", "Raw means point the wrong way"):                                        # opposite signs && |s.ad|>.3
        {"signs_differ": ONE, "abs_adjusted_difference": gt(0.3)},
    ("Regression you can push", "Where does a step matter most?"): {"gap_to_steepest": lt(0.0008)},     # s.dpmax-s.dp<.0008
    # Seeing distributions
    ("Seeing distributions", "Bars are probabilities"): {"mode": gte(4)},                                # tallest bar at 4 or more
    ("Seeing distributions", "Match a bar to its jump"): {"cursor": {"eq": 3}},                          # s.x0===3
    ("Seeing distributions", "Densities can go above 1"): {"l": gt(1)},                                  # s.q.l>1
    ("Seeing distributions", "Balance it"): {"balanced": ONE},                                           # g.ok
    ("Seeing distributions", "See where the variance comes from"): {"p": {"gte": 0.485, "lte": 0.515}},  # |p-.5|<.015
    ("Seeing distributions", "Bernoulli variance"): {"variance": near(0.16, 0.004)},                    # |p(1-p)-.16|<.004
    ("Seeing distributions", "Aim the mean"): {"n": {"eq": 15}, "mean": near(6, 0.08)},                 # n===15 && |np-6|<.08
    ("Seeing distributions", "A quiet week"): {"p_zero": near(0.05, 0.0055)},                           # |e^-l-.05|<.0055
    ("Seeing distributions", "Average wait"): {"mean": near(4, 0.06)},                                  # |1/p-4|<.06
    ("Seeing distributions", "Waiting for r successes"): {"r": {"eq": 3}},                               # s.q.r===3
    ("Seeing distributions", "Sampling without replacement"): {"n": {"eq": 20}},                         # s.q.n===20
    ("Seeing distributions", "Spread depends on length only"): {"width": near(6, 0.12)},                # |b-a-6|<.12
    ("Seeing distributions", "The 97.5th percentile"): {"cdf_at_cursor": near(0.975, 0.0025)},          # |Phi(z)-.975|<.0025
    ("Seeing distributions", "Why the ±½?"): {"toggled": gte(2)},                                        # a.toggled>=2
    ("Seeing distributions", "Mean wait"): {"mean": near(2, 0.05)},                                     # |1/l-2|<.05
    ("Seeing distributions", "Sums of waits look normal"): {"a": gte(10)},                               # s.q.a>=10
    ("Seeing distributions", "Shape a proportion"): {"a": near(6, 0.05), "b": near(2, 0.05)},          # |a-6|<.05 && |b-2|<.05
}


# ---------------------------------------------------------------------------------------------------------------
# Step 1: read a page.

def _patch(page_html: str) -> tuple[str, list[str]]:
    """Rebind every mount* function to a recorder and expose the arrays instead of rendering."""
    names = re.findall(r"function (mount\w+)\(", page_html)
    inject = (
        "window.__calls=[];window.__C=C;window.__QZ=(typeof QZ!=='undefined')?QZ:null;"
        "window.__ABOUT=(typeof ABOUT!=='undefined')?ABOUT:null;"
        "window.__DIST=(typeof DIST!=='undefined')?Object.fromEntries(Object.entries(DIST).map(([k,D])=>[k,{n:D.n,tx:D.tx}])):null;"
        "window.__rec=(n,a)=>{window.__calls.push([n,a]);return {redraw(){}}};"
        + "".join(f"{n}=(...a)=>window.__rec('{n}',a.slice(1,-1));" for n in names))
    marker = "\nrender();\nlet lw=0;"
    if page_html.count(marker) != 1:
        raise SystemExit("prototype page changed shape: cannot find the first render() call")
    return page_html.replace(marker, "\n" + inject + "\nlet lw=0;"), names


_SERIALIZE = """() => {
  const plain = (v) => JSON.parse(JSON.stringify(v, (k, x) => (typeof x === 'function' ? { fn: x.toString() } : x)));
  const ser = (c) => {
    const o = {};
    for (const [k, v] of Object.entries(c)) {
      if (typeof v === 'function') {
        o[k] = { fn: v.toString() };
        if (k === 'w' || k === 'fig') {            // a widget closure: record the mount call it makes
          window.__calls.length = 0;
          try { v({ id: 'x' }, () => {}); } catch (e) { o[k].err = String(e); }
          o[k].calls = window.__calls.map(([n, a]) => [n, plain(a)]);
        }
      } else o[k] = plain(v);
    }
    return o;
  };
  return { cards: window.__C.map(ser), quiz: window.__QZ ? plain(window.__QZ) : null,
           about: window.__ABOUT ? plain(window.__ABOUT) : null, dist: window.__DIST ? plain(window.__DIST) : null };
}"""


def read_page(path: Path) -> dict:
    from playwright.sync_api import sync_playwright

    page_html, _names = _patch(path.read_text(encoding="utf-8"))
    chromium = Path("/opt/pw-browsers/chromium")
    with sync_playwright() as p:
        kwargs = {"args": ["--no-sandbox"]}
        if chromium.exists():
            kwargs["executable_path"] = str(chromium)
        browser = p.chromium.launch(**kwargs)
        pg = browser.new_page()
        errors: list[str] = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        # No network: KaTeX (a CDN script) is replaced by a stub, everything else is refused.
        pg.route("**/*", lambda r: r.fulfill(status=200, content_type="text/javascript", body="window.renderMathInElement=()=>{};")
                 if r.request.url.endswith(".js") else (r.fulfill(status=200, content_type="text/css", body="")
                 if "katex" in r.request.url else r.abort()))
        pg.set_content(page_html)
        pg.wait_for_function("window.__C")
        data = pg.evaluate(_SERIALIZE)
        browser.close()
    if errors:
        raise SystemExit(f"{path.name}: page errors: {errors}")
    return data


# ---------------------------------------------------------------------------------------------------------------
# Step 2: card text, HTML -> the player's Markdown subset.

class Node:
    def __init__(self, tag: str, attrs=None):
        self.tag, self.attrs, self.kids = tag, dict(attrs or []), []


class _Tree(HTMLParser):
    VOID = {"br", "img", "hr", "input"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        n = Node(tag, attrs)
        self.stack[-1].kids.append(n)
        if tag not in self.VOID:
            self.stack.append(n)

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].kids.append(data)


PH_OPEN, PH_CLOSE = "", ""
BLOCKS = {"p", "ul", "ol", "table", "pre"}


class Problems(list):
    pass


def _protect(text: str):
    """Swap each TeX expression for a placeholder so the HTML parser never sees its `<` and `&`."""
    spans, _ = scan_tex(text)
    held, out, pos = [], [], 0
    for s in spans:
        out.append(text[pos:s.start])
        out.append(f"{PH_OPEN}{len(held)}{PH_CLOSE}")
        held.append(html.unescape(text[s.start:s.end]))
        pos = s.end
    out.append(text[pos:])
    return "".join(out), held


def _restore(text: str, held: list[str]) -> str:
    # A bare `<` inside TeX can be swallowed as the start of a tag where text is HTML; `\lt` renders the same.
    return re.sub(f"{PH_OPEN}(\\d+){PH_CLOSE}", lambda m: held[int(m.group(1))].replace("<", "\\lt "), text)


def _inline(nodes, held, problems, *, in_li=False) -> str:
    out = []
    for n in nodes:
        if isinstance(n, str):
            t = re.sub(r"\s+", " ", n)
            if "\\" in t.replace(PH_OPEN, "").replace(PH_CLOSE, "") or "`" in t:
                problems.append(f"backslash or backtick in plain text: {t!r}")
            out.append(t.replace("*", "\\*"))
            continue
        inner = lambda: _inline(n.kids, held, problems, in_li=in_li)  # noqa: E731
        if n.tag in ("b", "strong"):
            out.append(_wrap("**", inner()))
        elif n.tag in ("em", "i"):
            out.append(_wrap("*", inner()))
        elif n.tag == "code":
            body = inner()
            if "`" in body:
                problems.append(f"backtick inside <code>: {body!r}")
            out.append(f"`{body}`")
        elif n.tag == "br":
            out.append("\\\n" + ("  " if in_li else ""))
        elif n.tag == "sup":
            out.append("\\(^{" + _restore(inner(), held).strip() + "}\\)")
        else:  # span, a, ...: keep the text
            out.append(inner())
    return "".join(out)


def _wrap(mark: str, text: str) -> str:
    stripped = text.strip()
    if not stripped:
        return text
    lead = text[: len(text) - len(text.lstrip())]
    trail = text[len(text.rstrip()):]
    return f"{lead}{mark}{stripped}{mark}{trail}"


def _text_of(n) -> str:
    return n if isinstance(n, str) else "".join(_text_of(k) for k in n.kids)


def _table(n: Node, held, problems) -> str:
    rows = []
    for tr in _find(n, "tr"):
        cells = [c for c in tr.kids if isinstance(c, Node) and c.tag in ("th", "td")]
        rows.append(([_inline(c.kids, held, problems).strip().replace("|", "\\|") for c in cells],
                     any(c.tag == "th" for c in cells)))
    if not rows:
        return ""
    width = max(len(r[0]) for r in rows)
    for r, _ in rows:
        r.extend([""] * (width - len(r)))
    header = rows[0][0]
    align = [":---"] + [":---:"] * (width - 1)
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join(align) + " |"]
    lines += ["| " + " | ".join(r) + " |" for r, _ in rows[1:]]
    return "\n".join(lines)


def _find(n: Node, tag: str):
    for k in n.kids:
        if isinstance(k, Node):
            if k.tag == tag:
                yield k
            elif k.tag in ("thead", "tbody", "tfoot"):
                yield from _find(k, tag)


def _block_list(n: Node, held, problems) -> str:
    items = []
    for li in (k for k in n.kids if isinstance(k, Node) and k.tag == "li"):
        text = _inline(li.kids, held, problems, in_li=True).strip()
        items.append(text)
    marker = (lambda i: f"{i + 1}. ") if n.tag == "ol" else (lambda i: "- ")
    return "\n".join(marker(i) + t for i, t in enumerate(items))


def to_markdown(source: str, problems: Problems | None = None) -> str:
    """Convert one HTML text field (with TeX between \\( \\) and \\[ \\]) to Markdown."""
    problems = problems if problems is not None else Problems()
    text, held = _protect(source)
    tree = _Tree()
    tree.feed(text)
    tree.close()
    blocks, run = [], []

    def flush():
        s = _inline(run, held, problems).strip()
        if s:
            blocks.append(s)
        run.clear()

    for n in tree.root.kids:
        if isinstance(n, Node) and n.tag in BLOCKS:
            flush()
            if n.tag == "p":
                blocks.append(_inline(n.kids, held, problems).strip())
            elif n.tag in ("ul", "ol"):
                blocks.append(_block_list(n, held, problems))
            elif n.tag == "table":
                blocks.append(_table(n, held, problems))
            elif n.tag == "pre":
                code = _restore(_text_of(n), held).strip("\n")
                blocks.append("```\n" + code + "\n```")
        else:
            run.append(n)
    flush()
    md = _restore("\n\n".join(b for b in blocks if b), held)
    for para in md.split("\n\n"):
        # A paragraph that opens like a block would be read as one.
        if re.match(r"^(?:>|#{1,6} |[-*] |\d+[.)] |\||```)", para) and not para.startswith(("- ", "1. ", "| ", "```")):
            problems.append(f"paragraph opens like a block: {para[:60]!r}")
    return md


def to_plain(source: str) -> str:
    """Title-like text: inline only, no breaks."""
    md = to_markdown(source)
    return re.sub(r"\s*\\\n\s*", " ", md.replace("\n", " ")).strip()


# ---------------------------------------------------------------------------------------------------------------
# Step 3: ids.

def slug_words(text: str) -> list[str]:
    spans, _ = scan_tex(text)
    out, pos = [], 0
    for s in spans:
        out.append(text[pos:s.start])
        out.append(" ")
        pos = s.end
    out.append(text[pos:])
    plain = "".join(out)
    plain = unicodedata.normalize("NFKD", plain).encode("ascii", "ignore").decode()
    plain = re.sub(r"\*|`", "", plain)
    return [w for w in re.split(r"[^a-z0-9]+", plain.lower()) if w]


def short_slug(text: str, limit: int) -> str:
    words, out = slug_words(text), []
    for w in words:
        if len("-".join(out + [w])) > limit:
            break
        out.append(w)
    return "-".join(out) or "card"


class Ids:
    def __init__(self):
        self.used: set[str] = set()

    def make(self, chapter: str, title: str) -> str:
        prefix = short_slug(chapter, 22)
        base = f"{prefix}-{short_slug(title, 64 - len(prefix) - 1)}"
        cid, n = base, 2
        while cid in self.used:
            suffix = f"-{n}"
            cid = base[: 64 - len(suffix)].rstrip("-") + suffix
            n += 1
        self.used.add(cid)
        return cid


# ---------------------------------------------------------------------------------------------------------------
# Step 4: widgets.

def widget_for(page: str, title: str, spec: dict) -> dict:
    """A library widget reference for a card's recorded widget (`w` or `fig`)."""
    if "balance" in spec:
        return {"name": "balance-game", "params": {}}
    if "approx" in spec:
        return {"name": "normal-approximation", "params": {}}
    if "k" in spec:                                           # the distribution explorer's own config
        params = {"family": FAMILIES[spec["k"]], "values": spec["q"], "panels": spec.get("panels", ["pmf"])}
        if spec.get("sliders"):
            params["sliders"] = spec["sliders"]
        if spec.get("x0") is not None:
            params["cursor"] = spec["x0"]
        if spec.get("mean") is False:
            params["show_mean"] = False
        if "live" in spec and spec["live"] is not None:
            params["show_p_zero"] = True                      # the one live readout the prototype used: P(X = 0)
        return {"name": "distribution-explorer", "params": params}
    calls = spec.get("calls") or []
    if len(calls) != 1:
        raise SystemExit(f"{page}: {title}: expected one widget call, got {calls}")
    name, args = calls[0]
    o = args[0] if args else None
    if name == "mountGroups":
        params = {"controls": [CONTROLS[c] for c in o.get("controls", [])]}
        if "m" in o:
            params["means"] = o["m"]
        if "s" in o:
            params["spreads"] = o["s"]
        if "w3" in o:
            params["weight_group_3"] = o["w3"]
        return {"name": "conditioning-groups", "params": params}
    if name == "mountJoint":
        params = {"shape": SHAPES[o["k"]]}
        if "rho" in o:
            params["rho"] = o["rho"]
        if o.get("rhoSlider"):
            params["rho_slider"] = True
        if "j0" in o:
            params["slice"] = o["j0"]
        return {"name": "joint-slicer", "params": params}
    if name == "mountConv":
        return {"name": "convolution", "params": {"case": CASES[o]}}
    if name == "mountDiag":
        params = {"point": o["sel"]}
        if "move" in o:
            params["start"] = o["move"]
        return {"name": "leverage-influence", "params": params}
    simple = {"mountPull": "tower-pull-out", "mountTrain": "train-variance", "mountCov": "covariance-votes",
              "mountCLT": "clt-simulator", "mountTable": "joint-table", "mountReduce": "marginal-reduction",
              "mountESS": "extra-sums-of-squares", "mountAnova": "anova-means", "mountAncova": "ancova-adjusted",
              "mountLogit": "logistic-curve", "mountMixed": "mixed-cdf"}
    if name in simple:
        return {"name": simple[name], "params": {}}
    raise SystemExit(f"{page}: {title}: no library widget for {name}")


# ---------------------------------------------------------------------------------------------------------------
# Step 5: cards.

def tolerance_for(card: dict) -> float:
    """The prototype graded |x - a| <= tol, with tol = c.tol or max(0.006, 0.5% of |a|)."""
    return card["tol"] if "tol" in card else max(0.006, abs(card["a"]) * 0.005)


def dist_body(key: str, data: dict) -> tuple[str, str]:
    """A concept card for a distribution family, from the prototype's DIST and ABOUT tables."""
    about, d = data["about"][key], data["dist"][key]
    head, params, example = about
    lines = [f"**{to_plain(head)}**", ""]
    lines += [f"- **{to_plain(sym)}**: {to_plain(desc)}" for sym, desc in params]
    formula = d["tx"].replace("<", "\\lt ")
    lines += ["", f"> **Example.** {to_plain(example)}", "", f"\\[{formula}\\]"]
    return d["n"], "\n".join(lines)


def convert_page(path: Path, ids: Ids, problems: Problems) -> dict:
    page = path.stem
    meta = PAGES[page]
    data = read_page(path)
    chapters: dict[str, list] = {}
    quiz_cards: list[dict] = []
    seen_targets = set()
    dropped: list[str] = []

    def md(s: str) -> str:
        return to_markdown(s, problems)

    def question(c: dict, chapter: str, quiz: bool, number: int | None = None) -> dict:
        stem = c["q"]
        title = to_plain(stem)
        card = {"id": ids.make(chapter, title), "type": "multiple-choice", "status": "published",
                "title": md(stem), "body": ""}
        if c.get("num"):
            card.update(type="numeric", answer=c["a"], tolerance={"value": tolerance_for(c), "kind": "absolute"})
        else:
            card.update(options=[{"text": to_plain(o)} for o in c["opts"]], correct=c["a"])
        card["explanation"] = md(c["why"])
        if c.get("mixed"):
            card["widget"] = {"name": "mixed-cdf", "params": {}}
        card["added"] = True
        if quiz:
            card["tags"] = ["quiz"]
        return card

    for c in data["cards"]:
        t, chapter = c["t"], c.get("ch")
        if t == "results":
            continue
        if t == "quiz":
            continue                                   # rebuilt below from QZ, in order
        if t == "concept" and chapter == QUIZ_CHAPTER:
            # The page's own introduction to its quiz. It promises a retry flow that the player does not have,
            # and the player introduces the quiz itself.
            dropped.append(f"{page}: concept card {to_plain(c['title'])!r} (introduces the quiz)")
            continue
        bucket = chapters.setdefault(chapter, [])
        if t == "concept":
            if "dist" in c:
                title, body = dist_body(c["dist"], data)
                card = {"id": ids.make(chapter, title), "type": "concept", "status": "published", "title": title,
                        "body": body, "added": True}
            else:
                card = {"id": ids.make(chapter, to_plain(c["title"])), "type": "concept", "status": "published",
                        "title": to_plain(c["title"]), "body": md(c["body"])}
                if c.get("mixed"):
                    card["widget"] = {"name": "mixed-cdf", "params": {}}
                card["added"] = True
        elif t == "poke":
            key = (page, c["title"])
            if key not in TARGETS:
                raise SystemExit(f"no target translation for {key}")
            seen_targets.add(key)
            card = {"id": ids.make(chapter, to_plain(c["title"])), "type": "try-it", "status": "published",
                    "title": to_plain(c["title"]), "body": "", "widget": widget_for(page, c["title"], c["w"]),
                    "prompt": to_plain(c["goal"]), "target": TARGETS[key], "reveal": md(c["after"]), "added": True}
        elif t == "q":
            card = question(c, chapter, False)
        else:
            raise SystemExit(f"{page}: unknown card type {t}")
        bucket.append(card)

    unused = {k for k in TARGETS if k[0] == page} - seen_targets
    if unused:
        raise SystemExit(f"target translations without a card: {sorted(unused)}")

    for z in data["quiz"] or []:
        stem, options, correct, why = z
        quiz_cards.append(question({"q": stem, "opts": options, "a": correct, "why": why}, QUIZ_CHAPTER, True))

    lesson_chapters = [{"id": short_slug(name, 40), "title": to_plain(name), "cards": cards}
                       for name, cards in chapters.items()]
    if quiz_cards:
        lesson_chapters.append({"id": short_slug(QUIZ_CHAPTER, 40), "title": QUIZ_CHAPTER, "cards": quiz_cards})
    for d in dropped:
        print("dropped:", d)
    return {"schema_version": 1, "id": meta["lesson"], "title": page,
            "course": dict(COURSES[meta["course"]]), "chapters": lesson_chapters}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(ROOT / "web" / "lessons"))
    args = ap.parse_args()
    out = Path(args.out)
    ids: dict[str, Ids] = {c: Ids() for c in COURSES}
    problems = Problems()
    written = []
    for page, meta in PAGES.items():
        lesson = convert_page(PROTOTYPE / f"{page}.html", ids[meta["course"]], problems)
        dest = out / meta["course"] / f"{meta['lesson']}.json"
        dest.parent.mkdir(parents=True, exist_ok=True)
        write_lesson(dest, lesson)
        n = sum(len(ch["cards"]) for ch in lesson["chapters"])
        print(f"{dest.relative_to(ROOT) if dest.is_relative_to(ROOT) else dest}: {n} cards")
        written.append(f"{meta['course']}/{meta['lesson']}.json")
    (out / "index.json").write_text(json.dumps({"lessons": written}, indent=2) + "\n", encoding="utf-8")
    if problems:
        print("\nText the converter could not map safely:")
        for p in problems:
            print("  -", p)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
