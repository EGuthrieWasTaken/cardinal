"""Server settings: where to listen, where data lives and how access is controlled.

Everything comes from the environment (`CARDINAL_*`) with command-line flags layered on top,
so the same image or package runs on a laptop and on a home server.
"""

from __future__ import annotations

import ipaddress
import os
import re
from dataclasses import dataclass, replace
from datetime import time
from pathlib import Path

DEFAULT_PORT = 8765
TRUST_PROXY_MODES = ("cloudflare-access",)
MIN_TOKEN_LENGTH = 16
DEFAULT_EXPORT_AT = "03:00"
EXPORT_AT = re.compile(r"([01]\d|2[0-3]):([0-5]\d)")


class SettingsError(ValueError):
    """The settings cannot be used; the message says which ones would."""


def is_loopback(host: str) -> bool:
    """True for addresses that only this computer can reach."""
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def default_data_dir() -> Path:
    env = os.environ.get("XDG_DATA_HOME")
    base = Path(env) if env else Path.home() / ".local" / "share"
    return base / "cardinal"


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = DEFAULT_PORT
    data_dir: Path = Path("data")
    token: str | None = None
    trust_proxy: str | None = None
    access_team_domain: str | None = None
    access_audience: str | None = None
    #: Static signing keys for assertions: a JWKS document, or a path to a file holding one.
    #: When unset, the team's published keys are fetched from the team domain.
    access_keys: str | None = None
    #: Force the pairing cookie's Secure flag on or off. By default it is Secure whenever the
    #: request arrived over HTTPS (directly, or through a proxy that says so).
    secure_cookies: bool | None = None
    #: Where the nightly (and on-demand) export writes lesson JSON. Unset means no export.
    export_dir: Path | None = None
    #: The time of day the nightly export runs, `HH:MM` in the server's local time.
    export_at: str = DEFAULT_EXPORT_AT

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "Settings":
        e = os.environ if env is None else env

        def get(name: str) -> str | None:
            value = e.get(name)
            return value.strip() if value and value.strip() else None

        port = get("CARDINAL_PORT")
        secure = get("CARDINAL_SECURE_COOKIES")
        export_dir = get("CARDINAL_EXPORT_DIR")
        return cls(
            host=get("CARDINAL_HOST") or "127.0.0.1",
            port=int(port) if port else DEFAULT_PORT,
            data_dir=Path(get("CARDINAL_DATA_DIR") or default_data_dir()),
            token=get("CARDINAL_TOKEN"),
            trust_proxy=get("CARDINAL_TRUST_PROXY"),
            access_team_domain=get("CARDINAL_ACCESS_TEAM_DOMAIN"),
            access_audience=get("CARDINAL_ACCESS_AUDIENCE"),
            access_keys=get("CARDINAL_ACCESS_KEYS"),
            secure_cookies=None if secure is None else secure.lower() in ("1", "true", "yes", "on"),
            export_dir=Path(export_dir) if export_dir else None,
            export_at=get("CARDINAL_EXPORT_AT") or DEFAULT_EXPORT_AT,
        )

    def with_overrides(self, **changes: object) -> "Settings":
        return replace(self, **{k: v for k, v in changes.items() if v is not None})

    @property
    def export_time(self) -> time:
        """`export_at` as a time of day. Only meaningful once `validate` has accepted it."""
        hour, minute = self.export_at.split(":")
        return time(int(hour), int(minute))

    # -- access mode ------------------------------------------------------------------

    @property
    def access_mode(self) -> str:
        """`proxy`, `token` or `loopback` (no authentication, loopback only)."""
        if self.trust_proxy:
            return "proxy"
        if self.token:
            return "token"
        return "loopback"

    def validate(self) -> None:
        """Refuse settings that would expose the service without access control."""
        if self.trust_proxy and self.token:
            raise SettingsError(
                "CARDINAL_TOKEN and CARDINAL_TRUST_PROXY are both set. Choose one access mode: "
                "a bearer token, or a trusted proxy whose assertion cardinal verifies."
            )
        if self.token and len(self.token) < MIN_TOKEN_LENGTH:
            raise SettingsError(
                f"CARDINAL_TOKEN must be at least {MIN_TOKEN_LENGTH} characters. "
                "Make one with: python3 -c 'import secrets; print(secrets.token_urlsafe(32))'"
            )
        if self.trust_proxy and self.trust_proxy not in TRUST_PROXY_MODES:
            raise SettingsError(
                f"CARDINAL_TRUST_PROXY={self.trust_proxy!r} is not supported; "
                f"use one of: {', '.join(TRUST_PROXY_MODES)}."
            )
        if self.trust_proxy:
            missing = [
                name
                for name, value in (
                    ("CARDINAL_ACCESS_TEAM_DOMAIN", self.access_team_domain),
                    ("CARDINAL_ACCESS_AUDIENCE", self.access_audience),
                )
                if not value
            ]
            if missing:
                raise SettingsError(
                    f"Trusted-proxy mode ({self.trust_proxy}) also needs {' and '.join(missing)}, "
                    "so that every request's assertion can be verified."
                )
        if not EXPORT_AT.fullmatch(self.export_at):
            raise SettingsError(
                f"CARDINAL_EXPORT_AT={self.export_at!r} is not a time of day; write it as HH:MM, 24-hour, for example 03:00."
            )
        if self.export_dir is not None and self.export_dir.exists() and not self.export_dir.is_dir():
            raise SettingsError(f"CARDINAL_EXPORT_DIR={str(self.export_dir)!r} exists and is not a directory.")
        if not (0 <= self.port < 65536):
            raise SettingsError(f"CARDINAL_PORT must be between 0 and 65535, not {self.port}.")
        if self.access_mode == "loopback" and not is_loopback(self.host):
            raise SettingsError(
                f"Refusing to listen on {self.host!r} with no access control. "
                "Either listen on a loopback address (CARDINAL_HOST=127.0.0.1, the default), "
                "or set CARDINAL_TOKEN to require a bearer token, "
                "or set CARDINAL_TRUST_PROXY=cloudflare-access with CARDINAL_ACCESS_TEAM_DOMAIN "
                "and CARDINAL_ACCESS_AUDIENCE to trust a verified access proxy. "
                "See docs/deploy.md."
            )
