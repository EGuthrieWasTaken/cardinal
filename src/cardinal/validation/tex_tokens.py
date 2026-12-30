"""TeX read as symbols, so that one form can be looked for inside another.

`\\alpha_i` is in `\\nu+\\alpha_{i}` but not in `\\alpha_{ij}`: forms are compared token by token, not
letter by letter. What only changes the look (spaces, bracket sizes, braces around a single symbol,
alignment marks) does not count.
"""

from __future__ import annotations

import re
from functools import lru_cache

_TOKEN = re.compile(r"\\[A-Za-z]+\*?|\\.|\d+(?:\.\d+)?|\S", re.DOTALL)
#: Commands whose argument is words or a name, not symbols. The whole of it is one token.
_WORDS = re.compile(r"(\\(?:text[a-z]*|mbox|mathrm|operatorname\*?|begin|end))\s*\{([^{}]*)\}")
_LOOKS = {
    "&", "~", "\\,", "\\;", "\\:", "\\!", "\\>", "\\ ", "\\quad", "\\qquad", "\\thinspace", "\\enspace", "\\left", "\\right",
    *(f"\\{size}{side}" for size in ("big", "Big", "bigg", "Bigg") for side in ("", "l", "m", "r")),
    "\\displaystyle", "\\textstyle", "\\limits", "\\nolimits",
}
#: Two names of one symbol. Cards write `\lt`, because HTML can swallow a bare `<`.
_SAME = {"\\lt": "<", "\\gt": ">", "\\leq": "\\le", "\\geq": "\\ge", "\\ne": "\\neq", "\\bm": "\\boldsymbol"}


@lru_cache(maxsize=4096)
def tokens(tex: str) -> tuple[str, ...]:
    """The symbols of a TeX expression in order. Broken TeX gives what can be read of it."""
    out: list[str] = []
    opened: list[int] = []
    i = 0
    while i < len(tex):
        if named := _WORDS.match(tex, i):
            if named[1] not in ("\\begin", "\\end"):
                out.append(f"{named[1]}{{{' '.join(named[2].split())}}}")
            i = named.end()
            continue
        found = _TOKEN.match(tex, i)
        if found is None:
            i += 1
            continue
        token = found[0]
        if token[0].isdigit() and out and out[-1] in ("_", "^"):
            token = token[0]  # a script takes one digit unless it is braced
        i += len(token)
        if token in _LOOKS:
            continue
        if token == "{":
            opened.append(len(out))
            out.append(token)
        elif token == "}" and opened:
            start = opened.pop()
            if len(out) - start <= 2:
                del out[start]  # braces around one symbol, or around nothing
            else:
                out.append(token)
        else:
            out.append(_SAME.get(token, token))
    return tuple(out)


def contains(tex: str, form: str) -> bool:
    """Whether `form` is in `tex`, symbol for symbol. A form without a symbol is in nothing."""
    whole, part = tokens(tex), tokens(form)
    return bool(part) and any(whole[i:i + len(part)] == part for i in range(len(whole) - len(part) + 1))
