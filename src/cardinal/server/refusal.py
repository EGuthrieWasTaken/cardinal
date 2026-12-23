"""A request the service cannot do as asked, in the form an agent can act on."""

from __future__ import annotations


def clip(text: str, n: int = 60) -> str:
    """`text` on one line, cut short with an ellipsis, for quoting in a message."""
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1] + "…"


class Refused(ValueError):
    """What is wrong (`problem`), where (`card`, `field` or `where`) and, if there is one, the `fix`."""

    def __init__(
        self,
        problem: str,
        *,
        fix: str | None = None,
        card: str | None = None,
        field: str | None = None,
        where: str | None = None,
        also: tuple["Refused", ...] = (),
    ):
        super().__init__(problem)
        #: Further problems found in the same request, so an agent can fix them all in one go.
        self.also = tuple(also)
        self.problem = problem
        self.fix = fix
        self.card = card
        self.field = field
        self.where = where


def raise_all(problems: list[Refused]) -> None:
    """Raise the first of `problems`, carrying the rest as `also`, so a caller sees every problem at once."""
    if problems:
        first = problems[0]
        raise Refused(
            first.problem, fix=first.fix, card=first.card, field=first.field, where=first.where, also=tuple(problems[1:])
        )
