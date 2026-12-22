"""Finding model and the remediation snippets shared by all checks."""

SEVERITY_POINTS = {"critical": 35, "high": 15, "medium": 7, "low": 3, "info": 0}
CATEGORIES = ("Transport security", "Security headers", "Cookies",
              "DNS & email", "Information exposure")


def header_fix(name: str, value: str) -> dict[str, str]:
    return {
        "Nginx": f'add_header {name} "{value}" always;',
        "Apache": f'Header always set {name} "{value}"',
        "Express": f"app.use((req, res, next) => {{ res.setHeader('{name}', \"{value}\"); next(); }});",
        "IIS": f'<add name="{name}" value="{value}" />',
    }


def finding(key: str, title: str, severity: str, category: str, description: str,
            remediation: str, *, owasp: str = "", cwe: str = "",
            evidence: str = "", fixes: dict | None = None) -> dict:
    assert severity in SEVERITY_POINTS and category in CATEGORIES
    return {"key": key, "title": title, "severity": severity, "category": category,
            "description": description, "remediation": remediation, "owasp": owasp,
            "cwe": cwe, "evidence": evidence[:300], "fixes": fixes or {}}
