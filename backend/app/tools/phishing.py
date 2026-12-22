"""Explainable phishing-link analysis.

Purely lexical: the link is never opened, so checking a malicious URL is safe.
Each signal carries a fixed weight and the score is their sum, so every point
can be traced to a reason.
"""
import ipaddress
import math
import re
import unicodedata
from collections import Counter
from urllib.parse import unquote, urlsplit

from ..scanner.dns_checks import registrable_domain

BRANDS = {
    "paypal": {"paypal.com", "paypal.me"}, "apple": {"apple.com"},
    "icloud": {"icloud.com", "apple.com"}, "google": {"google.com", "google.com.my", "google.co.uk"},
    "microsoft": {"microsoft.com", "microsoftonline.com"}, "office365": {"office.com", "office365.com"},
    "amazon": {"amazon.com", "amazon.co.uk", "amazonaws.com"}, "facebook": {"facebook.com", "fb.com"},
    "instagram": {"instagram.com"}, "whatsapp": {"whatsapp.com"}, "netflix": {"netflix.com"},
    "linkedin": {"linkedin.com"}, "dropbox": {"dropbox.com"}, "github": {"github.com", "github.io"},
    "yahoo": {"yahoo.com"}, "adobe": {"adobe.com"}, "dhl": {"dhl.com"}, "fedex": {"fedex.com"},
    "binance": {"binance.com"}, "coinbase": {"coinbase.com"}, "metamask": {"metamask.io"},
    "steamcommunity": {"steamcommunity.com"}, "maybank": {"maybank.com", "maybank2u.com.my"},
    "cimb": {"cimb.com", "cimbclicks.com.my"}, "chase": {"chase.com"}, "wellsfargo": {"wellsfargo.com"},
}
OFFICIAL = set().union(*BRANDS.values())
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "ow.ly", "buff.ly", "cutt.ly",
              "rb.gy", "rebrand.ly", "shorturl.at", "s.id", "tiny.cc", "lnkd.in", "qr.ae"}
RISKY_TLDS = {"zip", "mov", "tk", "ml", "ga", "cf", "gq", "top", "xyz", "icu", "cam", "click",
              "work", "rest", "country", "kim", "loan", "men", "review", "sbs", "cfd", "buzz"}
FREE_HOSTS = ("web.app", "firebaseapp.com", "pages.dev", "workers.dev", "netlify.app",
              "vercel.app", "github.io", "weebly.com", "000webhostapp.com", "blogspot.com",
              "duckdns.org", "ngrok.io", "ngrok-free.app", "trycloudflare.com")
LURES = ("login", "log-in", "signin", "sign-in", "verify", "verification", "secure", "account",
         "update", "confirm", "password", "banking", "wallet", "suspend", "unlock", "invoice",
         "refund", "gift", "prize", "webscr", "recover")
CONFUSABLE = str.maketrans({"0": "o", "1": "l", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a",
                            "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y",
                            "і": "i", "ѕ": "s", "ԁ": "d", "ɡ": "g", "ο": "o", "α": "a"})


def _distance(a: str, b: str) -> int:
    """Edit distance counting a swapped pair of letters as one edit."""
    rows = [[max(i, j) if not i or not j else 0 for j in range(len(b) + 1)] for i in range(len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            cost = a[i - 1] != b[j - 1]
            rows[i][j] = min(rows[i - 1][j] + 1, rows[i][j - 1] + 1, rows[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                rows[i][j] = min(rows[i][j], rows[i - 2][j - 2] + 1)
    return rows[-1][-1]


def _entropy(text: str) -> float:
    return -sum(n / len(text) * math.log2(n / len(text)) for n in Counter(text).values()) if text else 0.0


def analyze(raw: str) -> dict:
    url = (raw or "").strip()
    if not url or len(url) > 2048 or any(c.isspace() or ord(c) < 32 for c in url):
        raise ValueError("Enter a single link up to 2048 characters.")
    had_scheme = "://" in url
    try:
        parts = urlsplit(url if had_scheme else "http://" + url)
        host = (parts.hostname or "").rstrip(".").lower()
        port = parts.port
    except ValueError as exc:
        raise ValueError("That does not look like a valid link.") from exc
    if parts.scheme not in ("http", "https") or not host or ("." not in host and ":" not in host):
        raise ValueError("Enter a web link, such as https://example.com/page.")

    signals: list[dict] = []

    def add(weight: int, title: str, detail: str):
        signals.append({"weight": weight, "title": title, "detail": detail})

    try:
        unicode_host = host.encode("ascii").decode("idna") if "xn--" in host else host
    except UnicodeError:
        unicode_host = host
    try:
        ipaddress.ip_address(host)
        is_ip = True
    except ValueError:
        is_ip = bool(re.fullmatch(r"(0x[0-9a-f]+|\d+)(\.(0x[0-9a-f]+|\d+)){0,3}", host))
    domain = host if is_ip else registrable_domain(host)
    official = domain in OFFICIAL
    labels = host.split(".")

    if parts.username or parts.password:
        add(45, "Hidden destination with '@'", f"Everything before the @ is ignored. The link really goes to {host}.")
    if is_ip:
        add(40, "Raw IP address", "Real services use domain names, not bare IP addresses.")
    if not is_ip and ("xn--" in host or any(ord(c) > 127 for c in unicode_host)):
        scripts = {unicodedata.name(c, "?").split()[0] for c in unicode_host if c.isalpha()}
        add(45 if len(scripts) > 1 else 15, "Internationalised domain",
            f"Displays as {unicode_host}. Look-alike letters can imitate another site.")

    if not official and not is_ip:
        skeleton = unicodedata.normalize("NFKC", unicode_host).translate(CONFUSABLE).replace("rn", "m").replace("vv", "w")
        tokens = [t for t in re.split(r"[.\-_]", host) if t]
        core = domain.split(".")[0]
        core_skeleton = core.translate(CONFUSABLE).replace("rn", "m").replace("vv", "w")
        for brand in BRANDS:
            if core == brand:
                add(20, f"'{brand}' under an unusual ending", f"{domain} is not one of the known {brand} domains.")
            elif brand in tokens or (len(brand) >= 6 and brand in host.replace("-", "")):
                add(45, f"Uses the name '{brand}'", f"The real owner of this address is {domain}, not {brand}.")
            elif brand in re.split(r"[.\-_]", skeleton) or core_skeleton == brand or \
                    (len(brand) >= 5 and _distance(core, brand) == 1):
                add(55, f"Imitates '{brand}'", f"{host} is spelled to look like {brand}.")
            else:
                continue
            break

    tld = labels[-1]
    if not is_ip and tld in RISKY_TLDS:
        add(15, f"Higher-risk ending .{tld}", "This ending is frequently used for throwaway domains.")
    if domain in SHORTENERS:
        add(25, "Shortened link", "The real destination is hidden until you open it.")
    if any(host.endswith("." + h) for h in FREE_HOSTS):
        add(20, "Free hosting service", "Anyone can publish a page here in minutes.")
    if parts.scheme == "http" and had_scheme:
        add(15, "No encryption (http)", "Anything typed on the page travels unprotected.")
    if port not in (None, 80, 443):
        add(15, f"Unusual port {port}", "Public websites rarely use custom ports.")
    if not is_ip and len(labels) - len(domain.split(".")) >= 3:
        add(15, "Many subdomains", "Long subdomain chains push the real domain out of view.")
    if host.count("-") >= 3:
        add(10, "Many hyphens", "Stuffing words into a domain is common in scams.")
    core = domain.split(".")[0]
    if not is_ip and len(core) >= 12 and _entropy(core) > 3.6 and sum(c.isdigit() for c in core) >= 3:
        add(15, "Random-looking domain", "The name looks machine generated.")

    haystack = (parts.netloc + parts.path + "?" + parts.query).lower()
    lures = [w for w in LURES if w in haystack]
    if lures and not official:
        add(min(25, 10 * len(lures)), "Pressure or credential words", ", ".join(lures[:5]))
    if len(url) > 100:
        add(5, "Very long link", f"{len(url)} characters.")
    if re.search(r"(https?:)?//[\w.-]+\.\w{2,}", unquote(parts.query)):
        add(10, "Another address inside the link", "It may redirect you somewhere else.")
    if re.search(r"\.(exe|scr|apk|msi|bat|cmd|vbs|js|jar|iso|img)$", parts.path, re.I):
        add(30, "Points to a program file", "Opening it could install software.")

    signals.sort(key=lambda s: -s["weight"])
    score = min(100, sum(s["weight"] for s in signals))
    verdict = "dangerous" if score >= 60 else "suspicious" if score >= 30 else "low risk"
    advice = {
        "dangerous": ["Do not open this link or enter any details.", "Report it and delete the message.",
                      "If you already signed in, change that password now."],
        "suspicious": ["Do not sign in through this link.", "Type the organisation's address yourself instead."],
        "low risk": ["No strong warning signs in the address itself. This does not prove the page is safe.",
                     "Still check who sent it and why."],
    }[verdict]
    safe_url = f"{parts.scheme}://{host}{':' + str(port) if port else ''}{parts.path}"
    return {"url": url, "safe_url": safe_url, "host": host, "domain": domain, "official": official,
            "score": score, "verdict": verdict, "signals": signals, "advice": advice}
