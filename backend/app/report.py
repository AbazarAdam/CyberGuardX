"""Self-contained printable HTML report. Every dynamic value is escaped."""
from html import escape

CSS = """
body{font:14px/1.55 system-ui,Segoe UI,sans-serif;color:#101828;max-width:860px;margin:32px auto;padding:0 24px}
h1{font-size:24px;margin:0}h2{font-size:17px;margin:28px 0 10px;border-bottom:1px solid #e4e7ec;padding-bottom:6px}
.sub{color:#667085;word-break:break-all}.grade{float:right;font-size:44px;font-weight:700;line-height:1}
table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:6px 8px;border-bottom:1px solid #e4e7ec}
.f{border:1px solid #e4e7ec;border-left:5px solid #98a2b3;border-radius:6px;padding:10px 14px;margin:10px 0;break-inside:avoid}
.critical{border-left-color:#b42318}.high{border-left-color:#e04f16}.medium{border-left-color:#dc9f04}.low{border-left-color:#2e90fa}
.tag{font-size:11px;text-transform:uppercase;font-weight:700;letter-spacing:.04em;color:#475467}
pre{background:#f2f4f7;padding:8px;border-radius:4px;white-space:pre-wrap;word-break:break-all;font-size:12px}
"""


def render(scan: dict) -> str:
    d, e = scan["data"], lambda v: escape(str(v), quote=True)
    rows = "".join(f"<tr><td>{e(k)}</td><td>{e(v)}/100</td></tr>" for k, v in d["categories"].items())
    counts = ", ".join(f"{n} {s}" for s, n in d["counts"].items() if n) or "none"
    items = []
    for f in d["findings"]:
        fixes = "".join(f"<div class=tag>{e(k)}</div><pre>{e(v)}</pre>" for k, v in f["fixes"].items())
        meta = " · ".join(x for x in (f["category"], f["owasp"], f["cwe"]) if x)
        evidence = f"<pre>{e(f['evidence'])}</pre>" if f["evidence"] else ""
        items.append(
            f"<div class='f {e(f['severity'])}'><div class=tag>{e(f['severity'])}</div><b>{e(f['title'])}</b>"
            f"<p>{e(f['description'])}</p>{evidence}<p><b>Fix:</b> {e(f['remediation'])}</p>{fixes}"
            f"<div class=sub>{e(meta)}</div></div>")
    return (
        "<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'>"
        f"<title>CyberGuardX report - {e(d['host'])}</title><style>{CSS}</style>"
        f"<div class=grade>{e(d['grade'])}</div><h1>Website security report</h1>"
        f"<div class=sub>{e(d['final_url'])}<br>{e(scan['created_at'])} · score {e(d['score'])}/100</div>"
        f"<h2>Summary</h2><p>Findings: {e(counts)}.</p><table>{rows}</table>"
        f"<h2>Findings</h2>{''.join(items) or '<p>No issues found.</p>'}"
        "<p class=sub>Passive checks only. A good grade does not mean the site has no vulnerabilities, "
        "and this is not a compliance audit.</p></html>")


def to_csv(findings: list[dict]) -> str:
    import csv
    import io
    out = io.StringIO()
    writer = csv.writer(out)
    fields = ("severity", "title", "category", "owasp", "cwe", "evidence", "remediation")
    writer.writerow(fields)
    for f in findings:
        # A leading quote stops spreadsheets treating site-controlled text as a formula.
        writer.writerow([("'" + v) if v[:1] in "=+-@\t\r" else v for v in (f[k] for k in fields)])
    return out.getvalue()
