"""TLS certificate and protocol checks."""
import socket
import ssl
import warnings
from datetime import datetime, timezone

from cryptography import x509
from cryptography.x509.oid import NameOID

from ..netguard import TargetError, resolve_public, unverified_context
from .findings import finding

A02 = "A02:2021 Cryptographic Failures"
CAT = "Transport security"


def _handshake(ip: str, host: str, context: ssl.SSLContext, timeout: float):
    with socket.create_connection((ip, 443), timeout) as raw:
        with context.wrap_socket(raw, server_hostname=host) as tls:
            return tls.version(), tls.cipher()[0], tls.getpeercert(binary_form=True)


def _name(name: x509.Name, oid) -> str:
    values = name.get_attributes_for_oid(oid)
    return str(values[0].value) if values else ""


def _accepts_legacy(ip: str, host: str, timeout: float) -> bool:
    try:
        ctx = unverified_context()
        ctx.set_ciphers("DEFAULT:@SECLEVEL=0")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            ctx.minimum_version = ssl.TLSVersion.TLSv1
            ctx.maximum_version = ssl.TLSVersion.TLSv1_1
        _handshake(ip, host, ctx, timeout)
        return True
    except (OSError, ValueError):
        return False


def check_tls(host: str, timeout: float = 8.0) -> tuple[dict, list[dict]]:
    info: dict = {"available": False}
    out: list[dict] = []
    try:
        ip = resolve_public(host, 443)
        error = ""
        try:
            version, cipher, der = _handshake(ip, host, ssl.create_default_context(), timeout)
        except ssl.SSLError as exc:
            error = getattr(exc, "verify_message", "") or exc.reason or str(exc)
            version, cipher, der = _handshake(ip, host, unverified_context(), timeout)
    except (OSError, TargetError) as exc:
        info["error"] = f"HTTPS is not reachable: {exc}"
        return info, out

    cert = x509.load_der_x509_certificate(der)
    expires = cert.not_valid_after_utc
    days = (expires - datetime.now(timezone.utc)).days
    info.update(
        available=True, trusted=not error, version=version, cipher=cipher,
        subject=_name(cert.subject, NameOID.COMMON_NAME),
        issuer=_name(cert.issuer, NameOID.ORGANIZATION_NAME) or _name(cert.issuer, NameOID.COMMON_NAME),
        expires=expires.date().isoformat(), days_left=days)

    if error:
        out.append(finding(
            "cert-untrusted", "Certificate is not trusted", "critical", CAT,
            "Browsers will warn visitors, and the connection cannot be proven to reach the real site.",
            "Install a certificate from a trusted authority, with the full chain and the right host name.",
            owasp=A02, cwe="CWE-295", evidence=error))
    if 0 <= days < 21:
        out.append(finding(
            "cert-expiring", "Certificate expires soon", "medium", CAT,
            "The site will show errors once the certificate lapses.",
            "Renew now and automate renewal.", owasp=A02, cwe="CWE-298", evidence=f"{days} day(s) left"))
    if version in ("TLSv1", "TLSv1.1") or _accepts_legacy(ip, host, timeout):
        out.append(finding(
            "tls-legacy", "Obsolete TLS 1.0 / 1.1 is accepted", "medium", CAT,
            "These protocol versions are deprecated and have known weaknesses.",
            "Allow only TLS 1.2 and TLS 1.3.", owasp=A02, cwe="CWE-327",
            fixes={"Nginx": "ssl_protocols TLSv1.2 TLSv1.3;", "Apache": "SSLProtocol -all +TLSv1.2 +TLSv1.3"}))
    return info, out
