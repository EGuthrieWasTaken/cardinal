"""A course's file-naming scheme: a template such as `{COURSE} {Title} Lec{NN} {Kind}.{ext}`."""

from __future__ import annotations

import re

from .refusal import Refused

DEFAULT_SCHEME = "{COURSE} {Title} Lec{NN} {Kind}.{ext}"
#: What a scheme may refer to, with what each stands for.
FIELDS = {
    "COURSE": "the course's code",
    "Title": "the file's title, or the course's when it has none",
    "NN": "the lecture number, two digits",
    "Kind": "the kind of material",
    "ext": "the file's extension",
}
_FIELD = re.compile(r"\{([^{}]*)\}")


def check_scheme(scheme: str) -> Refused | None:
    """Why `scheme` cannot be a course's naming scheme, or None if it can."""

    def bad(problem: str) -> Refused:
        known = ", ".join(f"`{{{f}}}` ({what})" for f, what in FIELDS.items())
        return Refused(problem, field="naming_scheme",
                       fix=f"write a file name from these fields: {known}; the default is `{DEFAULT_SCHEME}`")

    if not scheme.strip():
        return bad("the naming scheme is empty")
    if "/" in scheme or "\\" in scheme:
        return bad("the naming scheme names a file, so it cannot hold a folder")
    if re.search(r"[{}]", _FIELD.sub("", scheme)):
        return bad(f"the naming scheme `{scheme}` has an unmatched brace")
    unknown = [f for f in _FIELD.findall(scheme) if f not in FIELDS]
    if unknown:
        return bad(f"the naming scheme has no field {', '.join(f'`{{{f}}}`' for f in unknown)}")
    return None


_SEPARATOR = re.compile(r"([ _\-]+)")
_UNFIT = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_EXTENSION = re.compile(r"(?<=[^/\\])\.(?=[0-9]*[A-Za-z])([A-Za-z0-9]{1,8})$")


def file_name(location: str) -> str:
    """The file's name as its location shows it: the last part of a path or of a URL's path. May be empty."""
    path = location
    if "://" in location:
        path = re.split(r"[?#]", location.split("://", 1)[1])[0].partition("/")[2]
    return re.split(r"[/\\]", path)[-1].strip()


def canonical_name(scheme: str, *, course: str, title: str, kind: str, lecture: int | None, location: str) -> str:
    """The name the scheme gives a file. A part of the scheme with nothing to fill it, such as `Lec{NN}` for a
    syllabus, is left out along with the separator before it."""
    shown = kind.replace("-", " ").title()
    found = _EXTENSION.search(file_name(location))
    values = {"COURSE": course, "Title": title, "NN": f"{lecture:02d}" if lecture else "", "Kind": shown,
              "ext": found.group(1) if found else ""}
    stem = scheme.removesuffix(".{ext}")
    ending = f".{values['ext']}" if stem != scheme and values["ext"] else ""
    name = ""
    pieces = _SEPARATOR.split(stem)
    for i in range(0, len(pieces), 2):
        if all(values[f] for f in _FIELD.findall(pieces[i])):
            text = _FIELD.sub(lambda m: values[m.group(1)], pieces[i])
            name += (pieces[i - 1] if name else "") + text
    return " ".join(_UNFIT.sub("-", name or shown).split()) + ending
