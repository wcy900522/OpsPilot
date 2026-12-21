"""Regression coverage for real-client-IP resolution.

The per-IP login lockout is only as good as this function, and it has a failure
mode worse than being wrong: behind a reverse proxy the socket peer is the
*proxy*, so falling back to it would give every user the same address and let
five failed logins from anyone lock out the whole platform.
"""
from __future__ import annotations

import pytest

from app.api.deps import client_ip
from app.core.config import settings


@pytest.fixture(autouse=True, params=["shared", "k8s_http", "k8s_ws", "k8s_legacy"])
def ip_resolver(request, monkeypatch):
    if request.param == "k8s_legacy":
        from app.api import k8s_management
        monkeypatch.setattr(__import__(__name__), "client_ip", k8s_management._client_ip)
    elif request.param != "shared":
        from app.api import kubernetes_center
        resolver = kubernetes_center._request_ip if request.param == "k8s_http" else kubernetes_center._client_ip
        monkeypatch.setattr(__import__(__name__), "client_ip", resolver)


class _Request:
    def __init__(self, headers: dict[str, str] | None = None, peer: str | None = "10.9.9.9"):
        self.headers = {key.lower(): value for key, value in (headers or {}).items()}
        self.client = type("C", (), {"host": peer})() if peer else None


@pytest.fixture
def proxied(monkeypatch):
    monkeypatch.setattr(settings, "client_ip_header", "x-real-ip")
    monkeypatch.setattr(settings, "trusted_proxy_cidrs", "10.9.9.9/32,127.0.0.1/32")


@pytest.fixture
def direct(monkeypatch):
    monkeypatch.setattr(settings, "client_ip_header", "")


def test_configured_header_wins(proxied):
    request = _Request({"X-Real-IP": "203.0.113.7", "X-Forwarded-For": "1.2.3.4"})
    assert client_ip(request) == "203.0.113.7"


def test_falls_back_to_rightmost_forwarded_entry(proxied):
    """The right-most hop is the one our proxy appended; the rest is client input."""
    request = _Request({"X-Forwarded-For": "1.2.3.4, 5.6.7.8, 203.0.113.7"})
    assert client_ip(request) == "203.0.113.7"


def test_spoofed_forwarded_header_cannot_win(proxied):
    """A client-supplied left-most entry must not be taken as the client IP."""
    request = _Request({"X-Forwarded-For": "evil-spoof, 203.0.113.7"})
    assert client_ip(request) == "203.0.113.7"


def test_missing_proxy_header_keeps_ip_limiting(proxied):
    assert client_ip(_Request({}, peer="127.0.0.1")) == "127.0.0.1"


def test_blank_proxy_header_keeps_ip_limiting(proxied):
    assert client_ip(_Request({"X-Real-IP": "   "}, peer="127.0.0.1")) == "127.0.0.1"


def test_direct_exposure_uses_the_socket_peer(direct):
    """With no proxy declared, the peer really is the client."""
    assert client_ip(_Request({}, peer="198.51.100.5")) == "198.51.100.5"


def test_direct_exposure_ignores_client_supplied_headers(direct):
    """A forgeable header must not override the socket peer when there is no proxy."""
    request = _Request({"X-Real-IP": "203.0.113.7"}, peer="198.51.100.5")
    assert client_ip(request) == "198.51.100.5"


def test_no_peer_and_no_header_is_none(direct):
    assert client_ip(_Request({}, peer=None)) is None


def test_untrusted_peer_cannot_supply_proxy_headers(proxied):
    request = _Request({"X-Real-IP": "203.0.113.7", "X-Forwarded-For": "203.0.113.8"}, peer="198.51.100.5")
    assert client_ip(request) == "198.51.100.5"


def test_forwarded_chain_stops_at_first_untrusted_hop(proxied):
    request = _Request({"X-Forwarded-For": "203.0.113.1, 198.51.100.5, 10.9.9.9"})
    assert client_ip(request) == "198.51.100.5"


@pytest.mark.parametrize("value", ["spoof", "1.2.3.4, 5.6.7.8", "", "127.0.0.1:8000"])
def test_invalid_single_ip_header_does_not_disable_limit(proxied, value):
    assert client_ip(_Request({"X-Real-IP": value})) == "10.9.9.9"


def test_ipv4_mapped_ipv6_is_normalized(proxied):
    assert client_ip(_Request({"X-Real-IP": "::ffff:198.51.100.5"})) == "198.51.100.5"
