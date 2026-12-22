import socket

import pytest

from app import netguard
from app.netguard import TargetError


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.0.0.5", "192.168.1.1", "172.16.3.4", "169.254.169.254",
                                "0.0.0.0", "100.64.0.1", "::1", "fe80::1", "fc00::1", "::ffff:127.0.0.1",
                                "64:ff9b::7f00:1", "224.0.0.1"])
def test_private_addresses_are_refused(ip):
    assert not netguard.is_public_ip(ip)


def test_public_addresses_are_accepted():
    assert netguard.is_public_ip("93.184.216.34") and netguard.is_public_ip("2606:4700:4700::1111")


@pytest.mark.parametrize("url", ["ftp://example.com", "http://localhost", "http://user:pw@example.com",
                                 "http://example.com:8080", "https://site.gov", "http://exa mple.com",
                                 "file:///etc/passwd", "http://[::1]/", ""])
def test_bad_targets_are_refused(url):
    with pytest.raises(TargetError):
        netguard.parse_target(url)


def test_scheme_defaults_to_https():
    assert netguard.parse_target("Example.com").url == "https://example.com/"


def test_name_resolving_to_private_address_is_refused(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo",
                        lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 80)), (2, 1, 6, "", ("127.0.0.1", 80))])
    with pytest.raises(TargetError):
        netguard.resolve_public("example.com.attacker.test", 80)


def test_redirect_to_private_address_is_refused(monkeypatch):
    def fake(target, timeout, verify):
        netguard.resolve_public(target.host, target.port)
        return 302, {"location": "http://internal.example.org/"}, [], ""

    monkeypatch.setattr(netguard, "_request_once", fake)
    addresses = {"example.com": "93.184.216.34", "internal.example.org": "10.0.0.1"}
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, **k: [(2, 1, 6, "", (addresses[host], port))])
    with pytest.raises(TargetError):
        netguard.fetch("http://example.com/")
