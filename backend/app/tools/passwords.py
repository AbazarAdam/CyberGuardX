"""Password strength, breach exposure and generation. Nothing is stored or logged."""
import hashlib
import math
import re
import secrets
import string

import requests

from ..config import USER_AGENT

COMMON = """password 123456 123456789 qwerty 12345678 111111 1234567 123123 1234567890 abc123
password1 iloveyou 000000 qwerty123 1q2w3e4r admin welcome monkey dragon letmein login princess
sunshine master football baseball shadow superman michael jennifer trustno1 hello freedom
whatever ninja azerty secret passw0rd starwars computer charlie jordan summer winter spring
autumn flower cheese pepper ginger hunter buster soccer tigger pokemon batman access qazwsx
asdfgh zxcvbn killer harley thomas robert daniel andrew maggie cookie orange banana apple
mustang internet service canada hockey ranger google liverpool chelsea arsenal malaysia
changeme default root test guest user love angel""".split()
RANKS = {word: i + 1 for i, word in enumerate(COMMON)}
LEET = str.maketrans("@430$51!7", "aaeossiit")
WALKS = ("qwertyuiop", "asdfghjkl", "zxcvbnm", "1234567890", "abcdefghijklmnopqrstuvwxyz",
         "1qaz2wsx3edc4rfv5tgb6yhn7ujm")
SPECIALS = "!@#$%^&*()-_=+[]{}:,.?"


def _pool_size(pw: str) -> int:
    return (26 * any(c.islower() for c in pw) + 26 * any(c.isupper() for c in pw)
            + 10 * any(c.isdigit() for c in pw) + 33 * any(c in string.punctuation + " " for c in pw)
            + 100 * any(ord(c) > 127 for c in pw)) or 1


def _weak_spans(pw: str) -> list[tuple[int, int, float, str]]:
    """(start, end, bits it is really worth, description)"""
    lower = pw.lower()
    plain = lower.translate(LEET)
    spans = []
    for word, rank in RANKS.items():
        if len(word) < 4:
            continue
        for text in (lower, plain):
            at = text.find(word)
            if at >= 0:
                spans.append((at, at + len(word), math.log2(rank + 1) + 2, "Contains a very common password or word"))
                break
    for walk in WALKS:
        for source in (walk, walk[::-1]):
            i = 0
            while i < len(lower) - 2:
                j = i + 3
                if lower[i:j] in source:
                    while j < len(lower) and lower[i:j + 1] in source:
                        j += 1
                    spans.append((i, j, 6.0, "Contains a keyboard or alphabet sequence"))
                    i = j
                else:
                    i += 1
    for match in re.finditer(r"(.{1,4}?)\1{2,}", pw):
        spans.append((*match.span(), len(match.group(1)) * 5.0, "Contains a repeated pattern"))
    for match in re.finditer(r"(19|20)\d\d", pw):
        spans.append((*match.span(), 7.0, "Contains a year"))
    return spans


def estimate_bits(pw: str) -> tuple[float, list[str]]:
    per_char = math.log2(_pool_size(pw))
    used = [False] * len(pw)
    bits, issues = 0.0, []
    for start, end, worth, text in sorted(_weak_spans(pw), key=lambda s: s[0] - s[1]):
        if not any(used[start:end]):
            used[start:end] = [True] * (end - start)
            bits += min(worth, (end - start) * per_char)
            if text not in issues:
                issues.append(text)
    bits += per_char * used.count(False)
    return bits, issues


def _duration(seconds: float) -> str:
    if seconds < 1:
        return "instantly"
    for size, unit in ((31557600 * 100, "centuries"), (31557600, "years"), (2629800, "months"),
                       (86400, "days"), (3600, "hours"), (60, "minutes"), (1, "seconds")):
        if seconds >= size:
            value = seconds / size
            if value > 1e6:
                return f"over a million {unit}"
            return f"{value:,.0f} {unit.rstrip('s') if round(value) == 1 and unit != 'centuries' else unit}"
    return "instantly"


def breach_count(pw: str) -> int | None:
    """Times seen in known leaks. Only 5 hash characters leave this machine."""
    digest = hashlib.sha1(pw.encode("utf-8", "surrogatepass")).hexdigest().upper()
    try:
        resp = requests.get(f"https://api.pwnedpasswords.com/range/{digest[:5]}",
                            headers={"Add-Padding": "true", "User-Agent": USER_AGENT}, timeout=6)
        resp.raise_for_status()
    except requests.RequestException:
        return None
    for line in resp.text.splitlines():
        suffix, _, count = line.partition(":")
        if suffix == digest[5:]:
            return int(count)
    return 0


def analyze(pw: str, check_breaches: bool = True) -> dict:
    bits, issues = estimate_bits(pw)
    leaked = breach_count(pw) if check_breaches else None
    if len(pw) < 12:
        issues.insert(0, "Shorter than 12 characters")
    score = max(0, min(100, round(bits * 1.25)))
    if leaked:
        score = min(score, 10)
        issues.insert(0, f"Found {leaked:,} times in leaked password lists")
    elif pw.lower() in RANKS:
        score = min(score, 5)
    label = ("very weak" if score < 25 else "weak" if score < 50 else
             "fair" if score < 70 else "strong" if score < 90 else "excellent")
    guesses = 0 if leaked else 2 ** min(bits, 200) / 2
    tips = []
    if leaked:
        tips.append("Never use this password again, and change it wherever you did.")
    if len(pw) < 16:
        tips.append("Go longer: 16 characters or a passphrase of five or more words.")
    if issues:
        tips.append("Avoid common words, years and keyboard patterns.")
    tips.append("Use a password manager and a different password for every account.")
    tips.append("Turn on two-factor authentication.")
    scenarios = (("Online guessing (rate limited)", 10), ("Offline, slow hash (bcrypt)", 1e4),
                 ("Offline, fast hash on one GPU", 1e10), ("Offline, GPU cluster", 1e12))
    return {"score": score, "label": label, "bits": round(bits, 1), "length": len(pw), "issues": issues,
            "tips": tips, "breach_count": leaked, "breach_checked": leaked is not None,
            "crack_times": [{"scenario": n, "time": _duration(guesses / r)} for n, r in scenarios]}


def generate(mode: str, length: int) -> dict:
    if mode == "passphrase":
        consonants, vowels = "bdfghjklmnprstvz", "aeiou"
        words = max(4, min(10, length))
        syllable = lambda: secrets.choice(consonants) + secrets.choice(vowels)
        value = "-".join(syllable() + syllable() + secrets.choice(consonants) for _ in range(words))
        bits = words * (2 * math.log2(16 * 5) + math.log2(16))
    else:
        length = max(12, min(128, length))
        groups = [string.ascii_lowercase, string.ascii_uppercase, string.digits, SPECIALS]
        alphabet = "".join(groups)
        while True:
            value = "".join(secrets.choice(alphabet) for _ in range(length))
            if all(any(c in g for c in value) for g in groups):
                break
        bits = length * math.log2(len(alphabet))
    return {"password": value, "bits": round(bits), "mode": mode}
