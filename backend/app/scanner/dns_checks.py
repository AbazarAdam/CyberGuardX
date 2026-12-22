"""DNS and email-authentication records.

A lookup that fails (timeout, broken resolver) is reported as "unknown" and
never counted against the site.
"""
import dns.exception
import dns.resolver

from .findings import finding

CAT = "DNS & email"
A05 = "A05:2021 Security Misconfiguration"
A07 = "A07:2021 Identification and Authentication Failures"

MULTI_SUFFIXES = {
    "co.uk", "org.uk", "ac.uk", "gov.uk", "com.au", "net.au", "org.au", "co.nz", "co.jp",
    "com.br", "com.cn", "com.my", "edu.my", "com.sg", "co.in", "co.za", "com.tr", "com.sa",
    "com.eg", "co.id", "co.kr", "com.mx", "com.ar", "com.hk", "com.tw", "edu.au", "edu.cn",
}


def registrable_domain(host: str) -> str:
    labels = host.lower().rstrip(".").split(".")
    if len(labels) <= 2:
        return ".".join(labels)
    keep = 3 if ".".join(labels[-2:]) in MULTI_SUFFIXES else 2
    return ".".join(labels[-keep:])


def lookup(name: str, rtype: str) -> list[str] | None:
    """Records as text; [] when none exist; None when the answer is unknown."""
    resolver = dns.resolver.Resolver()
    resolver.lifetime = 5.0
    try:
        answers = resolver.resolve(name, rtype)
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return []
    except dns.exception.DNSException:
        return None
    if rtype == "TXT":
        return [b"".join(r.strings).decode("utf-8", "replace") for r in answers]
    return [r.to_text() for r in answers]


def check_dns(host: str) -> tuple[dict, list[dict]]:
    domain = registrable_domain(host)
    out: list[dict] = []
    txt = lookup(domain, "TXT")
    dmarc_txt = lookup(f"_dmarc.{domain}", "TXT")
    mx = lookup(domain, "MX")
    ds = lookup(domain, "DS")
    caa = lookup(host, "CAA")
    if caa == [] and host != domain:
        caa = lookup(domain, "CAA")

    spf = None if txt is None else [t for t in txt if t.lower().startswith("v=spf1")]
    dmarc = None if dmarc_txt is None else [t for t in dmarc_txt if t.lower().startswith("v=dmarc1")]
    info = {"domain": domain, "mx": mx, "spf": spf, "dmarc": dmarc, "dnssec": ds, "caa": caa}

    if spf == []:
        out.append(finding(
            "spf-missing", "No SPF record", "medium", CAT,
            "Receiving mail servers cannot tell which servers may send mail for this domain.",
            "Publish a TXT record. A domain that sends no mail should use v=spf1 -all.",
            owasp=A07, cwe="CWE-290", evidence=domain, fixes={"DNS": f'{domain}. TXT "v=spf1 mx -all"'}))
    elif spf and len(spf) > 1:
        out.append(finding(
            "spf-multiple", "More than one SPF record", "medium", CAT,
            "SPF evaluation fails when a domain publishes several records.",
            "Merge them into one record.", owasp=A05, evidence=" | ".join(spf)))
    elif spf and spf[0].lower().split()[-1] in ("+all", "all", "?all"):
        out.append(finding(
            "spf-permissive", "SPF allows any sender", "high", CAT,
            "The record authorises the whole internet to send mail as this domain.",
            "End the record with -all or ~all.", owasp=A07, cwe="CWE-290", evidence=spf[0]))

    if dmarc == []:
        out.append(finding(
            "dmarc-missing", "No DMARC record", "medium", CAT,
            "Spoofed mail using this domain is not rejected by policy.",
            "Publish a DMARC record, then tighten it from none to quarantine or reject.",
            owasp=A07, cwe="CWE-290", evidence=domain,
            fixes={"DNS": f'_dmarc.{domain}. TXT "v=DMARC1; p=quarantine; rua=mailto:dmarc@{domain}"'}))
    elif dmarc:
        tags = {k.strip().lower(): v for k, v in (p.split("=", 1) for p in dmarc[0].split(";") if "=" in p)}
        if tags.get("p", "none").strip().lower() == "none":
            out.append(finding(
                "dmarc-none", "DMARC is monitor-only", "low", CAT,
                "Failing messages are reported but still delivered.",
                "Move to p=quarantine or p=reject after reviewing reports.", owasp=A07, evidence=dmarc[0]))
    if ds == []:
        out.append(finding(
            "dnssec-missing", "DNSSEC is not enabled", "low", CAT,
            "DNS answers for this domain are not signed.",
            "Enable DNSSEC with your DNS provider and registrar.", owasp=A05, cwe="CWE-350"))
    if caa == []:
        out.append(finding(
            "caa-missing", "No CAA record", "info", CAT,
            "Any certificate authority may issue certificates for this domain.",
            "Add a CAA record naming the authorities you use.", owasp=A05,
            fixes={"DNS": f'{domain}. CAA 0 issue "letsencrypt.org"'}))
    return info, out
