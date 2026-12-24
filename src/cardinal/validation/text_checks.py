"""Control-character, TeX, acronym, source and spoken-summary checks."""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable

from .findings import ERROR, WARNING, Finding
from .textfields import card_text_fields, is_printout, scan_tex, strip_tex

# --------------------------------------------------------------------------
# Control characters: the trace of TeX commands lost to string escapes.
# --------------------------------------------------------------------------

_ESCAPE_LETTER = {
    "\t": "t", "\b": "b", "\f": "f", "\r": "r", "\v": "v", "\a": "a",
    "\x00": "0",
}
_CONTROL_NAME = {
    "\t": "tab", "\b": "backspace", "\f": "form feed", "\r": "carriage return",
    "\v": "vertical tab", "\a": "bell", "\x00": "NUL",
}


def _is_control(text: str, i: int) -> bool:
    ch = text[i]
    if ch == "\n":
        return False
    if ch == "\r" and text[i + 1:i + 2] == "\n":
        return False  # part of a CRLF line break
    return unicodedata.category(ch) == "Cc"


def check_control_chars(card_id: str, field: str, text: str) -> list[Finding]:
    out: list[Finding] = []
    for i in range(len(text)):
        if not _is_control(text, i):
            continue
        ch = text[i]
        name = _CONTROL_NAME.get(ch, f"U+{ord(ch):04X}")
        letter = _ESCAPE_LETTER.get(ch)
        rest = re.match(r"[A-Za-z]*", text[i + 1:]).group(0)
        if letter and rest:
            guess = "\\" + letter + rest
            out.append(Finding(
                ERROR, card_id, field,
                f"contains a {name} character before '{rest}'; a TeX command lost its backslash to a string escape",
                fix=f"write `{guess}`",
            ))
        else:
            out.append(Finding(ERROR, card_id, field, f"contains a {name} character (U+{ord(ch):04X})",
                               fix="remove it, or double the backslash if it was meant to start a TeX command"))
    return out


# --------------------------------------------------------------------------
# TeX: structural parse, plus the bare `<` warning.
# --------------------------------------------------------------------------

_CMD = re.compile(r"\\(?:[A-Za-z]+|.)", re.DOTALL)


def tex_problem(expr: str) -> str | None:
    """A structural problem in one TeX expression, or None.

    This is a fast static check (braces, \\left/\\right, \\begin/\\end,
    a dangling backslash). The render walk-through runs the real renderer and
    catches the rest, such as unknown commands.
    """
    depth = 0
    left_right: list[str] = []
    envs: list[str] = []
    i, n = 0, len(expr)
    while i < n:
        c = expr[i]
        if c == "\\":
            m = _CMD.match(expr, i)
            if not m:
                return "ends with a lone backslash"
            cmd = m.group(0)
            i = m.end()
            if cmd in ("\\{", "\\}", "\\\\"):
                continue
            if cmd in ("\\left", "\\right"):
                if cmd == "\\left":
                    left_right.append("left")
                else:
                    if not left_right:
                        return "has `\\right` without a matching `\\left`"
                    left_right.pop()
                continue
            if cmd in ("\\begin", "\\end"):
                m2 = re.match(r"\s*\{([^{}]*)\}", expr[i:])
                if not m2:
                    return f"has `{cmd}` without an environment name in braces"
                name = m2.group(1)
                i += m2.end()
                if cmd == "\\begin":
                    envs.append(name)
                else:
                    if not envs:
                        return f"has `\\end{{{name}}}` without a matching `\\begin`"
                    if envs[-1] != name:
                        return f"closes `{envs[-1]}` with `\\end{{{name}}}`"
                    envs.pop()
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth < 0:
                return "has a closing brace `}` with no opening brace"
        i += 1
    if depth > 0:
        return f"has {depth} unclosed brace{'s' if depth > 1 else ''} `{{`"
    if left_right:
        return "has `\\left` without a matching `\\right`"
    if envs:
        return f"never closes `\\begin{{{envs[-1]}}}`"
    return None


def check_tex(card_id: str, field: str, text: str) -> list[Finding]:
    out: list[Finding] = []
    spans, problems = scan_tex(text)
    for p in problems:
        out.append(Finding(ERROR, card_id, field, p.message))
    for s in spans:
        shown = text[s.start:s.end]
        problem = tex_problem(s.content)
        if problem:
            out.append(Finding(ERROR, card_id, field, f"TeX expression `{shown}` {problem}"))
        if "<" in s.content:
            out.append(Finding(
                WARNING, card_id, field,
                f"TeX expression `{shown}` contains a bare `<`, which HTML can swallow",
                fix="use `\\lt` instead of `<`",
            ))
    return out


# --------------------------------------------------------------------------
# Sources.
# --------------------------------------------------------------------------

def check_sources(card: dict[str, Any]) -> list[Finding]:
    if card.get("sources") or card.get("added") is True:
        return []
    return [Finding(ERROR, card.get("id"), "sources",
                    "card has no source and is not flagged `added`",
                    fix="cite a source file and page, or set `added: true`")]


# --------------------------------------------------------------------------
# Acronyms: spelled out on first use, judged in lesson order.
# --------------------------------------------------------------------------

_ACRONYM = re.compile(r"(?<![A-Za-z0-9])([A-Z][A-Z0-9]{1,})(?:'?s)?(?![A-Za-z0-9])")
_STOP = {"of", "the", "and", "for", "in", "a", "an", "to", "on", "with", "by"}


def _initials_match(words: list[str], acronym: str) -> bool:
    significant = [w for w in words if w.lower() not in _STOP]
    letters = [w[0].upper() for w in significant]
    # Acronyms may use the small words too (e.g. "AoV"); try both.
    every = [w[0].upper() for w in words]
    a = re.sub(r"[0-9]", "", acronym)
    return "".join(letters[-len(a):]) == a or "".join(every[-len(a):]) == a


def _is_expanded(text: str, start: int, end: int, acronym: str) -> bool:
    """`phrase (ACR)` or `ACR (phrase)` around the occurrence."""
    before = text[:start].rstrip()
    if before.endswith("("):
        words = re.findall(r"[A-Za-z][A-Za-z']*", before[:-1])
        if _initials_match(words[-8:], acronym):
            return True
    after = text[end:].lstrip()
    if after.startswith("("):
        inner = after[1:after.find(")")] if ")" in after else ""
        words = re.findall(r"[A-Za-z][A-Za-z']*", inner)
        if words and _initials_match(words, acronym):
            return True
    return False


def check_acronyms(lesson: dict[str, Any], cards: Iterable[tuple[dict, dict]], known: Iterable[str] = ()) -> list[Finding]:
    """Acronyms used before they are spelled out, but for those the lesson lists and those `known` in its course."""
    exempt = {*((lesson.get("course") or {}).get("acronyms") or []), *known}
    seen: set[str] = set()
    out: list[Finding] = []
    for _chapter, card in cards:
        for field, text in card_text_fields(card):
            if field == "spoken_summary" or is_printout(card, field):
                continue
            plain = strip_tex(text)
            for m in _ACRONYM.finditer(plain):
                acr = m.group(1)
                if acr in exempt or acr in seen:
                    continue
                seen.add(acr)
                if not _is_expanded(plain, m.start(1), m.end(1), acr):
                    out.append(Finding(
                        WARNING, card.get("id"), field,
                        f"acronym {acr} is used before it is spelled out",
                        fix=f"spell out {acr} here, or add it to the course's acronyms that need no expansion",
                    ))
    return out


# --------------------------------------------------------------------------
# Spoken summary: no symbols, TeX or Greek letters.
# --------------------------------------------------------------------------

_GREEK = {
    "α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon", "ζ": "zeta",
    "η": "eta", "θ": "theta", "ι": "iota", "κ": "kappa", "λ": "lambda", "μ": "mu",
    "ν": "nu", "ξ": "xi", "π": "pi", "ρ": "rho", "σ": "sigma", "τ": "tau",
    "υ": "upsilon", "φ": "phi", "χ": "chi", "ψ": "psi", "ω": "omega",
    "Γ": "capital gamma", "Δ": "delta", "Θ": "theta", "Λ": "lambda", "Ξ": "xi",
    "Π": "pi", "Σ": "sigma", "Φ": "phi", "Ψ": "psi", "Ω": "omega",
}
_SYMBOLS = {
    "²": " squared", "³": " cubed", "±": "plus or minus", "×": "times", "÷": "divided by",
    "≤": "at most", "≥": "at least", "≠": "is not equal to", "≈": "is approximately",
    "∑": "the sum of", "∏": "the product of", "√": "the square root of", "∞": "infinity",
    "∂": "partial", "∫": "the integral of", "∈": "in", "→": "goes to", "−": "minus",
    "=": " equals ", "<": " is less than ", ">": " is greater than ", "^": " to the power ",
}


def check_spoken_summary(card: dict[str, Any]) -> list[Finding]:
    text = card.get("spoken_summary")
    if not isinstance(text, str):
        return []
    found: list[str] = []
    if "\\(" in text or "\\[" in text or re.search(r"\\[A-Za-z]+", text) or "$" in text:
        found.append("TeX")
    chars = sorted({c for c in text if c in _GREEK or c in _SYMBOLS})
    found.extend(chars)
    if not found:
        return []
    fixed = text
    for c in chars:
        fixed = fixed.replace(c, _GREEK.get(c) or _SYMBOLS[c])
    fixed = re.sub(r"\s+", " ", fixed).strip()
    shown = ", ".join(f"'{c}'" if c != "TeX" else "TeX" for c in found)
    examples = [f"{c} → {_GREEK.get(c) or _SYMBOLS[c].strip()}" for c in chars[:3]]
    fix = "spell symbols out so they can be read aloud"
    if examples:
        fix += f" ({'; '.join(examples)}), for example: \"{fixed}\""
    return [Finding(WARNING, card.get("id"), "spoken_summary",
                    f"spoken summary contains symbols that do not read aloud: {shown}", fix=fix)]


def check_card_text(card: dict[str, Any]) -> list[Finding]:
    out: list[Finding] = []
    cid = card.get("id")
    for field, text in card_text_fields(card):
        out.extend(check_control_chars(cid, field, text))
        if field == "spoken_summary" or is_printout(card, field):
            continue
        out.extend(check_tex(cid, field, text))
    out.extend(check_sources(card))
    out.extend(check_spoken_summary(card))
    return out
