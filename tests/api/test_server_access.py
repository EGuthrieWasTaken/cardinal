"""Tasks 2.1–2.3: loopback by default, token mode with pairing, trusted-proxy assertions."""

from __future__ import annotations

import json
import re

import pytest

import helpers
from cardinal.server import access
from cardinal.server.app import create_app
from cardinal.server.settings import Settings, SettingsError

from serverkit import AUDIENCE, TEAM, Signer
from test_server_startup import ROOT, cardinal, clean_env  # noqa: F401  (shared subprocess helpers)

TOKEN = "t0ken-" + "x" * 30


# -- 2.1 safe default binding ---------------------------------------------------------------

def test_listening_on_all_interfaces_without_an_access_mode_does_not_start(tmp_path):
    r = cardinal("serve", "--host", "0.0.0.0", "--port", "0", "--data-dir", str(tmp_path / "d"))
    assert r.returncode == 2
    for hint in ("CARDINAL_TOKEN", "CARDINAL_TRUST_PROXY", "CARDINAL_HOST", "docs/deploy.md"):
        assert hint in r.stderr
    assert not (tmp_path / "d").exists(), "nothing should be created when startup is refused"


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.20", "example.test"])
def test_every_non_loopback_host_is_refused_without_an_access_mode(host):
    with pytest.raises(SettingsError, match="no access control"):
        Settings(host=host).validate()


@pytest.mark.parametrize("host", ["127.0.0.1", "127.9.9.9", "::1", "localhost"])
def test_loopback_hosts_need_no_access_mode(host):
    Settings(host=host).validate()


def test_a_token_or_a_trusted_proxy_allows_a_non_loopback_host():
    Settings(host="0.0.0.0", token=TOKEN).validate()
    Settings(host="0.0.0.0", trust_proxy="cloudflare-access", access_team_domain=TEAM, access_audience=AUDIENCE).validate()


def test_create_app_refuses_an_exposed_unprotected_configuration(tmp_path):
    with pytest.raises(SettingsError):
        create_app(Settings(host="0.0.0.0", data_dir=tmp_path))


def test_each_documented_start_up_error_names_the_missing_setting():
    with pytest.raises(SettingsError, match="CARDINAL_ACCESS_AUDIENCE"):
        Settings(trust_proxy="cloudflare-access", access_team_domain=TEAM).validate()
    with pytest.raises(SettingsError, match="CARDINAL_ACCESS_TEAM_DOMAIN"):
        Settings(trust_proxy="cloudflare-access", access_audience=AUDIENCE).validate()
    with pytest.raises(SettingsError, match="not supported"):
        Settings(trust_proxy="something-else").validate()
    with pytest.raises(SettingsError, match="Choose one access mode"):
        Settings(token=TOKEN, trust_proxy="cloudflare-access", access_team_domain=TEAM, access_audience=AUDIENCE).validate()
    with pytest.raises(SettingsError, match="at least"):
        Settings(token="short").validate()


# -- 2.2 token mode -------------------------------------------------------------------------

@pytest.fixture
def token_client(make_client, load):
    load(helpers.lesson(helpers.mc(status="published")))
    return make_client(host="127.0.0.1", token=TOKEN)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize("path", ["/", "/api/lessons", "/api/lessons/a-course/a-lesson", "/api/widgets/a-course/doubler", "/api/progress", "/js/player.js"])
def test_a_request_without_the_token_gets_401_and_no_content(token_client, path):
    r = token_client.get(path)
    assert r.status_code == 401
    assert "a-lesson" not in r.text and "Cardinal" not in r.text and "export" not in r.text
    assert r.headers["www-authenticate"].startswith("Bearer")


def test_a_browser_visit_without_the_token_is_told_how_to_pair(token_client):
    r = token_client.get("/", headers={"Accept": "text/html"})
    assert r.status_code == 401 and "text/html" in r.headers["content-type"] and "/pair#" in r.text


def test_a_wrong_token_gets_401(token_client):
    assert token_client.get("/api/lessons", headers=bearer("wrong-" + "x" * 30)).status_code == 401
    assert token_client.get("/api/lessons", headers=bearer(TOKEN[:-1])).status_code == 401
    assert token_client.get("/api/lessons", headers={"Authorization": f"Basic {TOKEN}"}).status_code == 401


def test_the_right_token_in_a_bearer_header_gets_in(token_client):
    r = token_client.get("/api/lessons", headers=bearer(TOKEN))
    assert r.status_code == 200 and r.json()["lessons"][0]["lesson"] == "a-lesson"
    assert token_client.post("/api/attempts", headers=bearer(TOKEN), json={}).status_code == 422  # reaches the app


def test_the_health_check_needs_no_credentials(token_client):
    r = token_client.get("/healthz")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_pairing_sets_a_long_lived_http_only_strict_cookie_and_the_cookie_works(token_client):
    page = token_client.get("/pair")
    assert page.status_code == 200 and "/api/pair" in page.text
    assert token_client.get("/api/lessons").status_code == 401
    r = token_client.post("/api/pair", json={"token": TOKEN})
    assert r.status_code == 204
    cookie = r.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie and "Path=/" in cookie
    assert int(re.search(r"Max-Age=(\d+)", cookie).group(1)) > 100 * 24 * 3600
    assert TOKEN not in cookie, "the cookie must not carry the token itself"
    assert token_client.get("/api/lessons").status_code == 200  # the jar now holds the cookie
    assert token_client.get("/").status_code == 200


def test_pairing_with_a_wrong_token_gets_401_and_no_cookie(token_client):
    r = token_client.post("/api/pair", json={"token": "nope" + "x" * 30})
    assert r.status_code == 401 and "set-cookie" not in r.headers
    assert token_client.get("/api/lessons").status_code == 401


def test_the_cookie_is_secure_over_https(token_client):
    r = token_client.post("/api/pair", json={"token": TOKEN}, headers={"X-Forwarded-Proto": "https"})
    assert "Secure" in r.headers["set-cookie"]
    r = token_client.post("/api/pair", json={"token": TOKEN})
    assert "Secure" not in r.headers["set-cookie"]


def test_a_forged_cookie_gets_401(token_client):
    token_client.cookies.set(access.COOKIE_NAME, TOKEN)  # the token itself is not the cookie value
    assert token_client.get("/api/lessons").status_code == 401
    token_client.cookies.set(access.COOKIE_NAME, "0" * 64)
    assert token_client.get("/api/lessons").status_code == 401


def test_rotating_the_token_invalidates_every_pairing(make_client, load):
    load(helpers.lesson(helpers.mc(status="published")))
    old = make_client(token=TOKEN)
    cookie = old.post("/api/pair", json={"token": TOKEN}).cookies[access.COOKIE_NAME]
    assert old.get("/api/lessons").status_code == 200
    rotated = make_client(token="rotated-" + "y" * 30)
    rotated.cookies.set(access.COOKIE_NAME, cookie)
    assert rotated.get("/api/lessons").status_code == 401
    assert rotated.get("/api/lessons", headers=bearer(TOKEN)).status_code == 401
    assert rotated.get("/api/lessons", headers=bearer("rotated-" + "y" * 30)).status_code == 200


def test_there_are_no_pairing_routes_outside_token_mode(client):
    assert client.get("/pair").status_code == 404
    assert client.post("/api/pair", json={"token": TOKEN}).status_code in (404, 405)


def test_loopback_mode_asks_for_nothing(client):
    assert client.get("/api/lessons").status_code == 200


# -- 2.3 trusted-proxy mode -----------------------------------------------------------------

@pytest.fixture
def proxy_client(make_client, load, signer):
    load(helpers.lesson(helpers.mc(status="published")))
    keys = json.dumps(signer.jwks)
    return make_client(trust_proxy="cloudflare-access", access_team_domain=TEAM, access_audience=AUDIENCE,
                       access_keys=keys)


def asserted(token: str) -> dict[str, str]:
    return {access.ASSERTION_HEADER: token}


def test_a_valid_signed_assertion_passes(proxy_client, signer):
    r = proxy_client.get("/api/lessons", headers=asserted(signer.token()))
    assert r.status_code == 200 and r.json()["lessons"][0]["lesson"] == "a-lesson"
    assert proxy_client.get("/", headers=asserted(signer.token())).status_code == 200


def test_a_request_with_no_assertion_gets_401_and_no_content(proxy_client):
    for path in ("/", "/api/lessons", "/js/player.js"):
        r = proxy_client.get(path)
        assert r.status_code == 401, path
        assert "a-lesson" not in r.text and "Cardinal" not in r.text


def test_a_bearer_token_is_not_an_assertion(proxy_client, signer):
    assert proxy_client.get("/api/lessons", headers={"Authorization": f"Bearer {signer.token()}"}).status_code == 401


@pytest.mark.parametrize(
    "why, kwargs",
    [
        ("expired", {"exp_in": -3600}),
        ("wrong audience", {"aud": "b" * 32}),
        ("wrong issuer", {"iss": "https://other-team.cloudflareaccess.com"}),
        ("unknown key id", {"kid": "key-unknown"}),
    ],
)
def test_expired_wrong_audience_wrong_issuer_and_unknown_key_assertions_get_401(proxy_client, signer, why, kwargs):
    r = proxy_client.get("/api/lessons", headers=asserted(signer.token(**kwargs)))
    assert r.status_code == 401, why


def test_an_assertion_signed_by_another_key_gets_401(proxy_client):
    stranger = Signer(kid="key-1")  # same key id, different key pair
    assert proxy_client.get("/api/lessons", headers=asserted(stranger.token())).status_code == 401


def _b64(data: bytes) -> str:
    import base64

    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def test_unsigned_and_symmetric_algorithm_assertions_get_401(proxy_client, signer):
    """The classic downgrade attacks: `alg: none`, and HS256 keyed with the public key."""
    import hashlib
    import hmac

    import jwt
    from cryptography.hazmat.primitives import serialization

    claims = {"aud": [AUDIENCE], "iss": f"https://{TEAM}", "exp": 4_000_000_000}
    unsigned = jwt.encode(claims, key=None, algorithm="none", headers={"kid": signer.kid})
    assert proxy_client.get("/api/lessons", headers=asserted(unsigned)).status_code == 401

    public_pem = signer.private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    signing_input = ".".join(
        _b64(json.dumps(part, separators=(",", ":")).encode())
        for part in ({"alg": "HS256", "typ": "JWT", "kid": signer.kid}, claims)
    )
    mac = hmac.new(public_pem, signing_input.encode(), hashlib.sha256).digest()
    assert proxy_client.get("/api/lessons", headers=asserted(f"{signing_input}.{_b64(mac)}")).status_code == 401
    assert proxy_client.get("/api/lessons", headers=asserted("not-a-token")).status_code == 401


def test_an_assertion_with_no_expiry_gets_401(proxy_client, signer):
    import jwt

    token = jwt.encode({"aud": [AUDIENCE], "iss": f"https://{TEAM}"}, signer.private, algorithm="RS256",
                       headers={"kid": signer.kid})
    assert proxy_client.get("/api/lessons", headers=asserted(token)).status_code == 401


def test_the_health_check_needs_no_assertion(proxy_client):
    assert proxy_client.get("/healthz").status_code == 200


def test_the_proxys_published_keys_are_fetched_from_the_team_domain(monkeypatch, make_client, load, signer):
    """Without static keys the verifier reads the team's certs URL (here the fetch is stubbed)."""
    import jwt

    fetched = []

    def fake_fetch(self):
        fetched.append(self.uri)
        return signer.jwks

    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", fake_fetch)
    load(helpers.lesson(helpers.mc(status="published")))
    c = make_client(trust_proxy="cloudflare-access", access_team_domain="example-team", access_audience=AUDIENCE)
    assert c.get("/api/lessons", headers=asserted(signer.token())).status_code == 200
    assert c.get("/api/lessons", headers=asserted(signer.token(aud="c" * 32))).status_code == 401
    assert fetched and set(fetched) == {f"https://{TEAM}/cdn-cgi/access/certs"}


def test_unusable_static_keys_stop_startup(tmp_path):
    with pytest.raises(SettingsError, match="CARDINAL_ACCESS_KEYS"):
        create_app(Settings(data_dir=tmp_path, trust_proxy="cloudflare-access", access_team_domain=TEAM,
                            access_audience=AUDIENCE, access_keys=str(tmp_path / "missing.json")))


def test_static_keys_can_be_a_file(make_client, load, signer, tmp_path):
    path = tmp_path / "keys.json"
    path.write_text(json.dumps(signer.jwks), encoding="utf-8")
    c = make_client(trust_proxy="cloudflare-access", access_team_domain=TEAM, access_audience=AUDIENCE,
                    access_keys=str(path))
    assert c.get("/api/lessons", headers=asserted(signer.token())).status_code == 200


def test_the_team_domain_can_be_given_in_any_usual_form():
    for given in ("example-team", "example-team.cloudflareaccess.com", "https://example-team.cloudflareaccess.com/"):
        assert access.normalise_team_domain(given) == TEAM
