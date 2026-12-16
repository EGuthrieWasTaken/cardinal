"""Start the service with Uvicorn and say where it is."""

from __future__ import annotations

import sys

import uvicorn

from . import version
from .app import create_app
from .settings import Settings, is_loopback


class _Server(uvicorn.Server):
    """Uvicorn, plus one plain line saying where cardinal is once it is really listening."""

    def __init__(self, config: uvicorn.Config, settings: Settings):
        super().__init__(config)
        self.settings = settings

    async def startup(self, sockets=None) -> None:  # type: ignore[override]
        await super().startup(sockets=sockets)
        if not self.started:
            return
        host, port = self.servers[0].sockets[0].getsockname()[:2]
        shown = "localhost" if is_loopback(self.settings.host) else host
        print(f"cardinal {version()} is running at http://{shown}:{port}/", flush=True)
        print(f"data directory: {self.settings.data_dir}", flush=True)
        if self.settings.access_mode == "token":
            print(f"token mode: pair each browser once by opening http://{shown}:{port}/pair#<your CARDINAL_TOKEN>", flush=True)
        elif self.settings.access_mode == "proxy":
            print(f"trusted-proxy mode: requests need a valid {self.settings.trust_proxy} assertion", flush=True)


def run(settings: Settings) -> int:
    settings.validate()
    app = create_app(settings, check_settings=False)
    config = uvicorn.Config(app, host=settings.host, port=settings.port, log_level="info", workers=1)
    server = _Server(config, settings)
    try:
        server.run()
    except KeyboardInterrupt:
        pass
    if not server.started:
        print("cardinal: the server did not start", file=sys.stderr)
        return 1
    return 0
