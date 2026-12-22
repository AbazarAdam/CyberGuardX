"""Analyse pasted email headers for spoofing and phishing signs. Fully offline."""
import re
from email.parser import HeaderParser
from email.utils import parseaddr

from ..scanner.dns_checks import registrable_domain
from .phishing import BRANDS


def _domain(value: str) -> str:
    address = parseaddr(value)[1]
    return address.rsplit("@", 1)[1].lower().strip(">") if "@" in address else ""


def analyze(raw: str) -> dict:
    msg = HeaderParser().parsestr(raw.strip())
    if not msg.get("From") and not msg.get("Received"):
        raise ValueError("Paste the full email headers (they include lines such as From: and Received:).")
    decode = lambda v: " ".join(str(v or "").split())
    sender = decode(msg.get("From"))
    from_domain = _domain(sender)
    signals: list[dict] = []

    def add(weight, title, detail):
        signals.append({"weight": weight, "title": title, "detail": detail})

    # Only the topmost Authentication-Results was added by the receiving server;
    # lower ones can be written by the sender.
    auth_header = decode((msg.get_all("Authentication-Results") or [""])[0])
    auth = {}
    for mech, weight in (("spf", 25), ("dkim", 25), ("dmarc", 35)):
        match = re.search(rf"\b{mech}=(\w+)", auth_header, re.I)
        auth[mech] = match.group(1).lower() if match else "not reported"
        if auth[mech] in ("fail", "softfail", "permerror"):
            add(weight, f"{mech.upper()} {auth[mech]}", "The receiving server could not authenticate the sender.")
    if not auth_header:
        add(10, "No authentication results", "The headers do not show SPF, DKIM or DMARC checks.")

    for header in ("Reply-To", "Return-Path"):
        other = _domain(decode(msg.get(header)))
        if other and from_domain and registrable_domain(other) != registrable_domain(from_domain):
            add(25 if header == "Reply-To" else 10, f"{header} points elsewhere",
                f"From is {from_domain}, but {header} is {other}.")
    display = parseaddr(sender)[0]
    if from_domain:
        owner = registrable_domain(from_domain)
        embedded = re.search(r"@([\w.-]+\.\w{2,})", display)
        if embedded and registrable_domain(embedded.group(1)) != owner:
            add(40, "Display name shows a different address", f"Shown: {display}. Real sender domain: {from_domain}.")
        for brand, domains in BRANDS.items():
            if re.search(rf"\b{brand}\b", display, re.I) and owner not in domains:
                add(35, f"Claims to be {brand}", f"The real sender domain is {from_domain}.")
                break

    hops = []
    for line in reversed(msg.get_all("Received") or []):
        text = decode(line)
        route, _, when = text.rpartition(";")
        hops.append({"route": (route or text)[:300], "time": when.strip()[:60] if route else ""})

    score = min(100, sum(s["weight"] for s in signals))
    return {"from": sender[:300], "to": decode(msg.get("To"))[:300], "subject": decode(msg.get("Subject"))[:300],
            "date": decode(msg.get("Date"))[:80], "auth": auth, "hops": hops[:30],
            "signals": sorted(signals, key=lambda s: -s["weight"]), "score": score,
            "verdict": "dangerous" if score >= 60 else "suspicious" if score >= 30 else "low risk"}
