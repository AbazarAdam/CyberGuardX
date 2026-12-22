"""Checks on the HTTP response: headers, cookies, page content, technologies."""
import re

from .findings import finding, header_fix

A01 = "A01:2021 Broken Access Control"
A02 = "A02:2021 Cryptographic Failures"
A03 = "A03:2021 Injection"
A05 = "A05:2021 Security Misconfiguration"
A06 = "A06:2021 Vulnerable and Outdated Components"
A08 = "A08:2021 Software and Data Integrity Failures"
HEADERS = "Security headers"


def _max_age(value: str) -> int:
    match = re.search(r'max-age\s*=\s*"?(\d+)', value, re.I)
    return int(match.group(1)) if match else 0


def check_headers(headers: dict[str, str], https: bool) -> list[dict]:
    out: list[dict] = []
    hsts = headers.get("strict-transport-security", "")
    hsts_value = "max-age=31536000; includeSubDomains"
    if https and _max_age(hsts) == 0:
        out.append(finding(
            "hsts-missing", "HSTS is not enabled", "high", HEADERS,
            "Browsers are not told to insist on HTTPS, so a network attacker can try to downgrade the connection.",
            "Send Strict-Transport-Security once every subdomain works over HTTPS.",
            owasp=A02, cwe="CWE-319", fixes=header_fix("Strict-Transport-Security", hsts_value)))
    elif https and _max_age(hsts) < 15552000:
        out.append(finding(
            "hsts-short", "HSTS lifetime is short", "low", HEADERS,
            "The HTTPS-only rule expires quickly on visitors' devices.",
            "Raise max-age to at least six months; one year is usual.",
            owasp=A02, cwe="CWE-319", evidence=hsts,
            fixes=header_fix("Strict-Transport-Security", hsts_value)))

    csp = headers.get("content-security-policy", "")
    csp_value = "default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
    directives = {}
    for part in csp.split(";"):
        words = part.strip().split()
        if words:
            directives.setdefault(words[0].lower(), [w.lower() for w in words[1:]])
    if not csp:
        out.append(finding(
            "csp-missing", "No Content-Security-Policy", "medium", HEADERS,
            "Nothing limits which scripts the browser may run, so any injected script executes.",
            "Add a policy. Start with Content-Security-Policy-Report-Only to find what would break.",
            owasp=A03, cwe="CWE-693", fixes=header_fix("Content-Security-Policy", csp_value)))
    else:
        script = directives.get("script-src", directives.get("default-src"))
        guarded = script and any(s.startswith(("'nonce-", "'sha")) or s == "'strict-dynamic'" for s in script)
        weak = [] if script else ["no script restriction"]
        if script:
            if "'unsafe-inline'" in script and not guarded:
                weak.append("'unsafe-inline'")
            if "'unsafe-eval'" in script:
                weak.append("'unsafe-eval'")
            if "*" in script or "https:" in script or "data:" in script:
                weak.append("wildcard script source")
        if weak:
            out.append(finding(
                "csp-weak", "Content-Security-Policy is weak", "medium", HEADERS,
                "The policy still allows the kind of script injection it exists to stop.",
                "Remove unsafe sources and use nonces or hashes for inline scripts.",
                owasp=A03, cwe="CWE-693", evidence=", ".join(weak)))

    if headers.get("x-content-type-options", "").strip().lower() != "nosniff":
        out.append(finding(
            "nosniff-missing", "MIME sniffing is not disabled", "low", HEADERS,
            "Browsers may guess a file's type and run content that was meant to be inert.",
            "Send X-Content-Type-Options: nosniff.", owasp=A05, cwe="CWE-16",
            fixes=header_fix("X-Content-Type-Options", "nosniff")))
    xfo = headers.get("x-frame-options", "").strip().lower()
    if "frame-ancestors" not in directives and xfo not in ("deny", "sameorigin"):
        out.append(finding(
            "clickjacking", "Page can be framed by other sites", "medium", HEADERS,
            "Another site can overlay this page invisibly and trick visitors into clicking it.",
            "Set CSP frame-ancestors, or X-Frame-Options for older browsers.",
            owasp=A05, cwe="CWE-1021", fixes=header_fix("X-Frame-Options", "DENY")))
    if not headers.get("referrer-policy"):
        out.append(finding(
            "referrer-missing", "No Referrer-Policy", "low", HEADERS,
            "Older browsers may send full page addresses to other sites.",
            "Send Referrer-Policy: strict-origin-when-cross-origin.", owasp=A01, cwe="CWE-200",
            fixes=header_fix("Referrer-Policy", "strict-origin-when-cross-origin")))
    if not headers.get("permissions-policy"):
        out.append(finding(
            "permissions-missing", "No Permissions-Policy", "info", HEADERS,
            "Camera, microphone and location access are not restricted for embedded content.",
            "Disable the browser features you do not use.", owasp=A05,
            fixes=header_fix("Permissions-Policy", "camera=(), microphone=(), geolocation=()")))

    origin = headers.get("access-control-allow-origin", "").strip()
    creds = headers.get("access-control-allow-credentials", "").lower() == "true"
    if origin == "null" and creds:
        out.append(finding(
            "cors-null", "CORS trusts the 'null' origin with credentials", "high", HEADERS,
            "Sandboxed pages can make signed-in requests and read the answers.",
            "Allow only named origins.", owasp=A01, cwe="CWE-942", evidence=origin))
    elif origin == "*":
        out.append(finding(
            "cors-wildcard", "CORS allows every origin", "info", HEADERS,
            "Fine for public data. Make sure nothing private is served this way.",
            "Name the allowed origins if the content is not public.", owasp=A01, cwe="CWE-942"))

    for name, label in (("server", "Server"), ("x-powered-by", "X-Powered-By"),
                        ("x-aspnet-version", "X-AspNet-Version")):
        value = headers.get(name, "")
        if re.search(r"\d+\.\d+", value):
            out.append(finding(
                f"version-{name}", f"{label} header reveals a software version", "low",
                "Information exposure",
                "Version numbers help attackers match the site against known vulnerabilities.",
                "Hide version details in the server configuration.", owasp=A06, cwe="CWE-200",
                evidence=f"{label}: {value}"))
    return out


def check_cookies(cookies: list[str], https: bool) -> list[dict]:
    missing: dict[str, list[str]] = {"Secure": [], "HttpOnly": [], "SameSite": []}
    for raw in cookies:
        parts = [p.strip() for p in raw.split(";")]
        name = parts[0].split("=", 1)[0][:60]
        attrs = {p.split("=", 1)[0].lower() for p in parts[1:]}
        if https and "secure" not in attrs:
            missing["Secure"].append(name)
        # Only session-like cookies must be hidden from scripts.
        if "httponly" not in attrs and re.search(r"sess|auth|token|sid$|jwt", name, re.I) \
                and not re.search(r"csrf|xsrf", name, re.I):
            missing["HttpOnly"].append(name)
        if "samesite" not in attrs:
            missing["SameSite"].append(name)
    info = {
        "Secure": ("medium", "Cookies can travel over unencrypted connections.", "CWE-614"),
        "HttpOnly": ("medium", "Scripts can read session cookies, so injected code can steal logins.", "CWE-1004"),
        "SameSite": ("low", "Cross-site request behaviour is left to browser defaults.", "CWE-1275"),
    }
    return [finding(f"cookie-{flag.lower()}", f"Cookies without the {flag} flag", info[flag][0], "Cookies",
                    info[flag][1], f"Add {flag} when setting these cookies.", owasp=A05,
                    cwe=info[flag][2], evidence=", ".join(sorted(set(names))))
            for flag, names in missing.items() if names]


def check_content(body: str, https: bool) -> list[dict]:
    out: list[dict] = []
    if https:
        mixed = re.findall(r'<(?:script|iframe|img|audio|video)\b[^<>]{0,500}?\bsrc\s*=\s*["\'](http://[^"\'\s>]+)', body, re.I)
        mixed += re.findall(r'<form\b[^<>]{0,500}?\baction\s*=\s*["\'](http://[^"\'\s>]+)', body, re.I)
        if mixed:
            out.append(finding(
                "mixed-content", "Secure page loads or submits over plain HTTP", "medium",
                "Transport security", "Those requests can be read or altered on the network.",
                "Use https:// addresses for every resource and form.", owasp=A02, cwe="CWE-319",
                evidence=mixed[0]))
    no_sri = [tag for tag in re.findall(r"<script\b[^<>]{0,800}>", body, re.I)
              if re.search(r'\bsrc\s*=\s*["\'](https?:)?//', tag, re.I) and "integrity=" not in tag.lower()]
    if no_sri:
        out.append(finding(
            "sri-missing", "External scripts without integrity checks", "info", "Security headers",
            f"{len(no_sri)} script(s) from other hosts would run even if that host were tampered with.",
            "Add Subresource Integrity hashes for version-pinned files.", owasp=A08, cwe="CWE-353",
            evidence=no_sri[0]))
    return out


TECH = [
    ("Nginx", "server", r"nginx"), ("Apache", "server", r"apache"), ("IIS", "server", r"microsoft-iis"),
    ("LiteSpeed", "server", r"litespeed"), ("PHP", "x-powered-by", r"php"),
    ("ASP.NET", "x-powered-by", r"asp\.net"), ("Express", "x-powered-by", r"express"),
    ("Next.js", "x-powered-by", r"next\.js"),
    ("Cloudflare", "server", r"cloudflare"), ("Vercel", "server", r"vercel"),
    ("AWS CloudFront", "via", r"cloudfront"), ("Varnish", "via", r"varnish"),
    ("Akamai", "server", r"akamaighost"), ("Sucuri WAF", "x-sucuri-id", r"."),
    ("Imperva WAF", "x-iinfo", r"."), ("Fastly", "x-served-by", r"cache-"),
]
HTML_TECH = [
    ("WordPress", r"/wp-(content|includes)/"), ("Drupal", r"/sites/(default|all)/|Drupal\.settings"),
    ("Joomla", r'content="Joomla'), ("React", r"data-reactroot|__NEXT_DATA__|react(-dom)?[.@][\w.-]{0,60}js"),
    ("Vue", r"data-v-[0-9a-f]{6}|vue(\.min)?\.js"), ("Angular", r"ng-version="),
    ("jQuery", r"jquery[\w.-]{0,60}\.js"), ("Bootstrap", r"bootstrap[\w.-]{0,60}\.(css|js)"),
]


def detect_tech(headers: dict[str, str], body: str) -> list[str]:
    found = [name for name, header, pattern in TECH
             if header in headers and re.search(pattern, headers[header], re.I)]
    found += [name for name, pattern in HTML_TECH if re.search(pattern, body, re.I)]
    return found
