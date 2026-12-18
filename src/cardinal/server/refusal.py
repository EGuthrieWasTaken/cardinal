"""A request the service cannot do as asked, in the form an agent can act on."""

from __future__ import annotations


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
