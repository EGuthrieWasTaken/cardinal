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


_WORD = r"[^\W\d_]+"
#: The label of a field at the end of the text before it: `Lec` in `Lec{NN}`, `Lec {NN}` and `(Lec. #{NN}`, or `Lecture No.`
_LABEL = re.compile(rf"(?:{_WORD}[ _\-.]?(?=n(?:o|r|um|umber)(?!{_WORD})))?(?:{_WORD}(?:\. ?|[ _\-])?)?[^\w \-.]*$", re.IGNORECASE)
_SEPARATORS = " _-."
#: What joins a field to the text before it.
_JOINTS = _SEPARATORS + ",;:([{"
_GLUED = re.compile(rf"^[^{re.escape(_SEPARATORS)}]*")
_UNFIT = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_EXTENSION = re.compile(r"(?<=[^/\\])\.(?=[0-9]*[A-Za-z])([A-Za-z0-9]{1,8})$")


def file_name(location: str) -> str:
    """The file's name as its location shows it: the last part of a path or of a URL's path. May be empty."""
    path = location
    if "://" in location:
        path = re.split(r"[?#]", location.split("://", 1)[1])[0].partition("/")[2]
    return re.split(r"[/\\]", path)[-1].strip()


def canonical_name(scheme: str, *, course: str, title: str, kind: str, lecture: int | None, location: str) -> str:
    """The name the scheme gives a file. A field with nothing to fill it, such as `{NN}` for a syllabus, is left out
    along with its label and the separator before them."""
    shown = kind.replace("-", " ").title()
    found = _EXTENSION.search(file_name(location))
    values = {"COURSE": course, "Title": title, "NN": f"{lecture:02d}" if lecture else "", "Kind": shown,
              "ext": found.group(1) if found else ""}
    stem = scheme.removesuffix(".{ext}")
    ending = f".{values['ext']}" if stem != scheme and values["ext"] else ""
    # The text before the first field, then each field with the text after it.
    before, *rest = _FIELD.split(stem)
    fields = list(zip(rest[::2], rest[1::2]))
    name = ""
    for i, (field, after) in enumerate(fields, start=1):
        if values[field]:
            name += before + values[field]
            before = after
            continue
        unlabelled = _LABEL.sub("", before)
        kept = unlabelled.rstrip(_JOINTS)
        after = _GLUED.sub("", after)
        if not after and i < len(fields):
            after = unlabelled[len(kept):]  # the next field followed without a separator of its own
        before = kept + (after if name or kept else after.lstrip(_SEPARATORS))
    name += before
    return " ".join(_UNFIT.sub("-", name or shown).split()) + ending
