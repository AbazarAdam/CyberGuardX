import pytest
import requests

from app.tools import breach, mailheaders, passwords, phishing


@pytest.mark.parametrize("url", ["https://www.google.com/search?q=cats", "https://github.com/AbazarAdam",
                                 "https://en.wikipedia.org/wiki/Phishing", "example.com",
                                 "https://www.maybank2u.com.my/home"])
def test_legitimate_links(url):
    assert phishing.analyze(url)["verdict"] == "low risk"


@pytest.mark.parametrize("url", [
    "http://paypal-login-verify.suspicious-site.com/secure", "http://192.168.1.1/admin/login.php",
    "https://google.com@evil.example/login", "http://paypa1.com/signin", "http://arnazon.com/account/verify",
    "https://xn--pple-43d.com/", "http://secure-microsoft-update.top/login"])
def test_phishing_links(url):
    assert phishing.analyze(url)["score"] >= 45


def test_invalid_link():
    with pytest.raises(ValueError):
        phishing.analyze("not a url")


def test_password_strength_ordering(monkeypatch):
    monkeypatch.setattr(passwords, "breach_count", lambda pw: 0)
    weak = passwords.analyze("Password123!")
    strong = passwords.analyze("vT9#qLm2$xRw7!pZk4&n")
    assert weak["score"] < 50 < 90 <= strong["score"]


def test_leaked_password_scores_low(monkeypatch):
    monkeypatch.setattr(passwords, "breach_count", lambda pw: 500)
    assert passwords.analyze("vT9#qLm2$xRw7!pZk4&n")["score"] <= 10


def test_breach_range_sends_only_prefix(monkeypatch):
    seen = {}

    class Reply:
        text = "1E4C9B93F3F0682250B6CF8331B7EE68FD8:42"
        raise_for_status = staticmethod(lambda: None)

    monkeypatch.setattr(requests, "get", lambda url, **k: seen.update(url=url) or Reply())
    assert passwords.breach_count("password") == 42
    assert seen["url"].endswith("/range/5BAA6")


def test_generator():
    value = passwords.generate("random", 24)["password"]
    assert len(value) == 24 and any(c.isupper() for c in value) and any(c.isdigit() for c in value)
    assert passwords.generate("passphrase", 5)["password"].count("-") == 4


class Reply:
    def __init__(self, status, payload=None):
        self.status_code, self._payload = status, payload

    def json(self):
        return self._payload


def test_breach_results(monkeypatch):
    payload = {"ExposedBreaches": {"breaches_details": [{
        "breach": "Demo", "xposed_date": "2019", "xposed_records": 10,
        "xposed_data": "Email addresses;Passwords", "details": "<b>x</b>"}]}}
    monkeypatch.setattr(requests, "get", lambda *a, **k: Reply(200, payload))
    result = breach.check("Someone@Example.com")
    assert result["count"] == 1 and result["risk"] == "high" and result["email"] == "so*****@example.com"


def test_breach_not_found(monkeypatch):
    monkeypatch.setattr(requests, "get", lambda *a, **k: Reply(200, {"ExposedBreaches": None}))
    assert breach.check("a@example.com")["breached"] is False


@pytest.mark.parametrize("reply", [Reply(429), Reply(500), Reply(200, {"oops": 1})])
def test_breach_failure_is_never_reported_as_safe(monkeypatch, reply):
    monkeypatch.setattr(requests, "get", lambda *a, **k: reply)
    with pytest.raises(breach.LookupUnavailable):
        breach.check("a@example.com")


SPOOF = """Received: from evil.example (203.0.113.9) by mx.test; Mon, 1 Dec 2026 10:00:00 +0000
Authentication-Results: mx.test; spf=fail; dkim=none; dmarc=fail
From: "PayPal Support" <help@evil.example>
Reply-To: grab@other.test
Subject: Your account is limited
"""


def test_spoofed_headers():
    result = mailheaders.analyze(SPOOF)
    assert result["verdict"] == "dangerous" and result["auth"]["spf"] == "fail"
