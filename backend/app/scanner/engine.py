"""Runs a passive website assessment and scores the result."""
import time
from typing import Callable

from .. import netguard
from . import dns_checks, http_checks, tls_checks
from .findings import CATEGORIES, SEVERITY_POINTS, finding

Progress = Callable[[int, str], None]


def grade_for(score: int) -> str:
    for limit, grade in ((90, "A"), (80, "B"), (70, "C"), (55, "D")):
        if score >= limit:
            return grade
    return "F"


def score_findings(findings: list[dict]) -> tuple[int, dict[str, int]]:
    def score(items):
        return max(0, 100 - sum(SEVERITY_POINTS[f["severity"]] for f in items))

    total = score(findings)
    if any(f["severity"] == "critical" for f in findings):
        total = min(total, 50)
    return total, {c: score([f for f in findings if f["category"] == c]) for c in CATEGORIES}


def _check_redirect(host: str) -> tuple[bool | None, list[dict]]:
    try:
        first = netguard.fetch(f"http://{host}/", follow=False)
    except (OSError, netguard.TargetError, netguard.http.client.HTTPException):
        return None, []  # port 80 closed is fine
    location = first.headers.get("location", "")
    if first.status in (301, 302, 303, 307, 308) and location.lower().startswith("https://"):
        return True, []
    return False, [finding(
        "no-https-redirect", "HTTP does not redirect to HTTPS", "high", "Transport security",
        "Visitors who type the address without https stay on an unencrypted connection.",
        "Redirect all port 80 traffic to HTTPS with a 301.", owasp="A02:2021 Cryptographic Failures",
        cwe="CWE-319", evidence=f"http://{host}/ returned {first.status}",
        fixes={"Nginx": "return 301 https://$host$request_uri;", "Apache": "Redirect permanent / https://example.com/"})]


def scan(url: str, progress: Progress = lambda pct, step: None) -> dict:
    started = time.monotonic()
    progress(5, "Validating the target")
    target = netguard.parse_target(url)
    netguard.resolve_public(target.host, target.port)

    progress(15, "Requesting the page")
    try:
        try:
            response = netguard.fetch(target.url)
        except OSError:
            if "://" in url:
                raise
            # No scheme was typed and HTTPS is closed: assess the plain HTTP site.
            response = netguard.fetch(f"http://{target.host}{target.path}")
    except netguard.TargetError:
        raise
    except (OSError, netguard.http.client.HTTPException) as exc:
        raise netguard.TargetError(f"Could not reach {target.host}: {exc}") from exc
    final = netguard.parse_target(response.url)
    https = final.scheme == "https"

    progress(35, "Checking headers, cookies and page content")
    findings = http_checks.check_headers(response.headers, https)
    findings += http_checks.check_cookies(response.cookies, https)
    findings += http_checks.check_content(response.body, https)
    technologies = http_checks.detect_tech(response.headers, response.body)

    progress(55, "Inspecting the TLS certificate")
    tls, tls_findings = tls_checks.check_tls(final.host)
    findings += tls_findings

    progress(70, "Testing the HTTP to HTTPS redirect")
    redirects, redirect_findings = _check_redirect(final.host)
    if not https:
        findings.append(finding(
            "no-https", "Site is served without HTTPS", "critical", "Transport security",
            "Everything sent to and from this site can be read or changed on the network.",
            "Install a certificate and serve the whole site over HTTPS.",
            owasp="A02:2021 Cryptographic Failures", cwe="CWE-319", evidence=response.url))
    else:
        findings += redirect_findings

    progress(82, "Looking up DNS and email records")
    dns_info, dns_findings = dns_checks.check_dns(target.host)
    findings += dns_findings

    progress(92, "Looking for a security contact")
    security_txt = False
    try:
        probe = netguard.fetch(f"{final.scheme}://{final.host}/.well-known/security.txt", timeout=5)
        security_txt = probe.status == 200 and "contact:" in probe.body.lower()
    except (OSError, netguard.TargetError, netguard.http.client.HTTPException):
        pass
    if not security_txt:
        findings.append(finding(
            "security-txt", "No security.txt file", "info", "Information exposure",
            "Researchers have no published way to report a vulnerability.",
            "Publish /.well-known/security.txt (RFC 9116).",
            fixes={"security.txt": "Contact: mailto:security@example.com\nExpires: 2027-12-31T00:00:00Z"}))

    order = list(SEVERITY_POINTS)
    findings.sort(key=lambda f: order.index(f["severity"]))
    score, categories = score_findings(findings)
    progress(100, "Done")
    return {
        "url": target.url, "final_url": response.url, "host": target.host,
        "status_code": response.status, "redirect_chain": response.chain,
        "score": score, "grade": grade_for(score), "categories": categories,
        "counts": {s: sum(f["severity"] == s for f in findings) for s in order},
        "findings": findings, "technologies": technologies, "tls": tls, "dns": dns_info,
        "http_redirects_to_https": redirects, "security_txt": security_txt,
        "headers": {k: v[:500] for k, v in response.headers.items() if k != "set-cookie"},
        "duration_ms": int((time.monotonic() - started) * 1000),
    }


def compare(old: dict, new: dict) -> dict:
    before = {f["key"]: f for f in old["findings"]}
    after = {f["key"]: f for f in new["findings"]}
    return {"previous_score": old["score"], "change": new["score"] - old["score"],
            "fixed": [before[k]["title"] for k in before.keys() - after.keys()],
            "new": [after[k]["title"] for k in after.keys() - before.keys()]}
