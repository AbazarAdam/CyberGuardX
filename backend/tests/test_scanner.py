from app import netguard
from app.scanner import dns_checks, engine, http_checks, jobs, tls_checks

GOOD = {
    "strict-transport-security": "max-age=31536000; includeSubDomains",
    "content-security-policy": "default-src 'self'; frame-ancestors 'none'",
    "x-content-type-options": "nosniff", "referrer-policy": "no-referrer",
    "permissions-policy": "camera=()",
}


def keys(findings):
    return {f["key"] for f in findings}


def test_hardened_headers_raise_nothing():
    assert http_checks.check_headers(GOOD, True) == []


def test_missing_headers_are_found():
    found = keys(http_checks.check_headers({"server": "nginx/1.18.0"}, True))
    assert {"hsts-missing", "csp-missing", "nosniff-missing", "clickjacking", "version-server"} <= found


def test_weak_csp_and_nonce_handling():
    weak = {**GOOD, "content-security-policy": "script-src 'self' 'unsafe-inline'; frame-ancestors 'none'"}
    assert keys(http_checks.check_headers(weak, True)) == {"csp-weak"}
    nonce = {**GOOD, "content-security-policy": "script-src 'nonce-abc' 'unsafe-inline'; frame-ancestors 'none'"}
    assert http_checks.check_headers(nonce, True) == []


def test_cookie_flags():
    found = http_checks.check_cookies(["sessionid=1; Path=/", "theme=dark; Secure; SameSite=Lax"], True)
    assert keys(found) == {"cookie-secure", "cookie-httponly", "cookie-samesite"}
    assert all("theme" not in f["evidence"] for f in found)


def test_mixed_content_and_sri():
    body = '<img src="http://cdn.test/a.png"><script src="https://cdn.test/a.js"></script>'
    assert keys(http_checks.check_content(body, True)) == {"mixed-content", "sri-missing"}


def test_unknown_dns_is_not_penalised(monkeypatch):
    monkeypatch.setattr(dns_checks, "lookup", lambda *a: None)
    assert dns_checks.check_dns("example.com")[1] == []


def test_missing_dns_records(monkeypatch):
    monkeypatch.setattr(dns_checks, "lookup", lambda *a: [])
    assert keys(dns_checks.check_dns("www.example.co.uk")[1]) == {
        "spf-missing", "dmarc-missing", "dnssec-missing", "caa-missing"}


def fake_site(monkeypatch, headers):
    def fetch(url, timeout=8.0, follow=True):
        if url.startswith("http://"):
            return netguard.Response(url, 301, {"location": "https://example.com/"}, [], "", [url], True)
        return netguard.Response(url, 200, headers, [], "<html>", [url], True)

    monkeypatch.setattr(netguard, "fetch", fetch)
    monkeypatch.setattr(netguard, "resolve_public", lambda *a: "93.184.216.34")
    monkeypatch.setattr(tls_checks, "check_tls", lambda host: ({"available": False, "error": "test"}, []))
    monkeypatch.setattr(dns_checks, "lookup", lambda *a: None)


def test_full_scan_and_comparison(monkeypatch):
    fake_site(monkeypatch, {})
    before = engine.scan("example.com")
    fake_site(monkeypatch, GOOD)
    after = engine.scan("example.com")
    assert after["score"] > before["score"] and after["grade"] == "A"
    change = engine.compare(before, after)
    assert "HSTS is not enabled" in change["fixed"] and change["new"] == []


def test_job_saves_without_query_string(monkeypatch):
    fake_site(monkeypatch, GOOD)
    jobs._jobs["t"] = {"status": "queued"}
    jobs._run("t", "https://example.com/?token=secret")
    from app import db
    saved = db.get(jobs.get("t")["scan_id"])
    assert "secret" not in str(saved)


def test_http_only_site_is_reported(monkeypatch):
    fake_site(monkeypatch, {})

    def fetch(url, timeout=8.0, follow=True):
        if url.startswith("https://"):
            raise ConnectionRefusedError
        return netguard.Response(url, 200, {}, [], "", [url], True)

    monkeypatch.setattr(netguard, "fetch", fetch)
    result = engine.scan("example.com")
    assert "no-https" in keys(result["findings"]) and result["score"] <= 50
