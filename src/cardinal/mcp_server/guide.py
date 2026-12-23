"""The authoring guide, served as an MCP prompt and as an MCP resource.

The text lives in `authoring_guide.md` beside this module (and ships with the package). It says what
validation enforces, what the tools enforce and what only the author can judge; a test ties every
rule it states to the code that enforces it.
"""

from __future__ import annotations

from functools import lru_cache
from importlib import resources

PROMPT = "authoring-guide"
URI = "cardinal://guide/authoring"
DESCRIPTION = (
    "The authoring guide: how to write cardinal cards, with the card types, the rules validation enforces "
    "and the conventions it cannot check. Read it before writing or fixing a lesson."
)


@lru_cache(maxsize=1)
def text() -> str:
    return resources.files(__package__).joinpath("authoring_guide.md").read_text(encoding="utf-8")


def register(server) -> None:
    @server.prompt(name=PROMPT, title="Cardinal authoring guide", description=DESCRIPTION)
    def authoring_guide() -> str:
        return text()

    @server.resource(URI, name=PROMPT, title="Cardinal authoring guide", description=DESCRIPTION, mime_type="text/markdown")
    def authoring_guide_resource() -> str:
        return text()
