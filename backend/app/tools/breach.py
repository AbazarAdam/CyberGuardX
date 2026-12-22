"""Email breach lookup against real breach intelligence.

Uses Have I Been Pwned when HIBP_API_KEY is set, otherwise the free
XposedOrNot API. If neither answers, the result is an error: this module never
invents breach data and never reports "safe" without a real answer.
"""
import html
import re
from urllib.parse import quote

import requests

from ..config import USER_AGENT, hibp_api_key


class LookupUnavailable(RuntimeError):
    pass


def mask(email: str) -> str:
    local, _, domain = email.partition("@")
    return f"{local[:2]}{'*' * max(2, len(local) - 2)}@{domain}"


def _get(url: str, headers: dict) -> requests.Response:
    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT, **headers}, timeout=10,
                            allow_redirects=False)
    except requests.RequestException as exc:
        raise LookupUnavailable("Could not reach the breach service. Check your internet connection.") from exc
    if resp.status_code == 429:
        raise LookupUnavailable("The breach service's rate limit was reached. Try again later.")
    if resp.status_code not in (200, 404):
        raise LookupUnavailable(f"The breach service returned an error ({resp.status_code}).")
    return resp


def _clean(text) -> str:
    return html.unescape(re.sub(r"<[^>]*>", "", str(text or ""))).strip()


def _number(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _hibp(email: str, key: str) -> list[dict]:
    resp = _get("https://haveibeenpwned.com/api/v3/breachedaccount/"
                f"{quote(email, safe='')}?truncateResponse=false", {"hibp-api-key": key})
    if resp.status_code == 404:
        return []
    return [{"name": _clean(b.get("Title") or b.get("Name")), "date": _clean(b.get("BreachDate")),
             "records": _number(b.get("PwnCount")), "data": [_clean(d) for d in b.get("DataClasses", [])],
             "description": _clean(b.get("Description"))} for b in resp.json()]


def _xposedornot(email: str) -> list[dict]:
    resp = _get(f"https://api.xposedornot.com/v1/breach-analytics?email={quote(email, safe='')}", {})
    if resp.status_code == 404:
        return []
    try:
        payload = resp.json()
        if "ExposedBreaches" not in payload:
            raise ValueError("unexpected response")
        details = (payload["ExposedBreaches"] or {}).get("breaches_details") or []
        return [{"name": _clean(b.get("breach")), "date": _clean(b.get("xposed_date")),
                 "records": _number(b.get("xposed_records")),
                 "data": [d.strip() for d in _clean(b.get("xposed_data")).split(";") if d.strip()],
                 "description": _clean(b.get("details"))} for b in details]
    except (ValueError, AttributeError, TypeError) as exc:
        raise LookupUnavailable("The breach service sent an unexpected response.") from exc


def check(email: str) -> dict:
    email = email.strip().lower()
    key = hibp_api_key()
    breaches = _hibp(email, key) if key else _xposedornot(email)
    breaches.sort(key=lambda b: b["date"], reverse=True)
    exposed = sorted({d for b in breaches for d in b["data"]})
    passwords = any("password" in d.lower() for d in exposed)
    risk = "none" if not breaches else "high" if passwords or len(breaches) > 3 else "medium"
    advice = (["Change the password on every affected service, and anywhere it was reused.",
               "Turn on two-factor authentication.", "Expect targeted phishing that mentions these services."]
              if breaches else
              ["No known breach lists this address. That is not a guarantee.",
               "Keep using unique passwords and two-factor authentication."])
    return {"email": mask(email), "breached": bool(breaches), "count": len(breaches), "risk": risk,
            "breaches": breaches, "exposed_data": exposed, "advice": advice,
            "source": "Have I Been Pwned" if key else "XposedOrNot"}
