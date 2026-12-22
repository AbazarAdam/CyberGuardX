"""SSRF-safe networking.

Every outbound connection to a user supplied target goes through this module:
the name is resolved once, every address must be public, and the socket is
opened to that exact address (so DNS rebinding cannot swap it afterwards).
Redirects are followed by hand and re-validated at each hop.
"""
import http.client
import ipaddress
import socket
import ssl
import time
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

from .config import USER_AGENT

ALLOWED_PORTS = {"http": 80, "https": 443}
BLOCKED_SUFFIXES = (".gov", ".mil", ".local", ".internal", ".localhost", ".home.arpa")
MAX_BODY = 512 * 1024
MAX_REDIRECTS = 5


class TargetError(ValueError):
    """The target is invalid or not allowed."""


@dataclass
class Target:
    scheme: str
    host: str
    port: int
    path: str

    @property
    def url(self) -> str:
        return f"{self.scheme}://{self.host}{self.path}"


def parse_target(raw: str) -> Target:
    raw = (raw or "").strip()
    if not raw or len(raw) > 2048:
        raise TargetError("Enter a website address up to 2048 characters long.")
    if any(c.isspace() or ord(c) < 32 for c in raw):
        raise TargetError("The address cannot contain spaces or control characters.")
    if "://" not in raw:
        raw = "https://" + raw
    try:
        parts = urlsplit(raw)
        port = parts.port
        host = (parts.hostname or "").rstrip(".").encode("idna").decode("ascii").lower()
    except (ValueError, UnicodeError) as exc:
        raise TargetError("That does not look like a valid web address.") from exc
    if parts.scheme not in ALLOWED_PORTS:
        raise TargetError("Only http and https addresses can be scanned.")
    if parts.username or parts.password:
        raise TargetError("Addresses containing a username or password are not accepted.")
    if not host or "." not in host or not all(c.isalnum() or c in ".-_" for c in host):
        raise TargetError("Enter a public domain name, such as example.com.")
    if port not in (None, ALLOWED_PORTS[parts.scheme]):
        raise TargetError("Only the standard ports 80 and 443 can be scanned.")
    if host.endswith(BLOCKED_SUFFIXES):
        raise TargetError("Government, military and internal domains are blocked.")
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    path = path.encode("ascii", "backslashreplace").decode("ascii")
    return Target(parts.scheme, host, ALLOWED_PORTS[parts.scheme], path)


def is_public_ip(value: str) -> bool:
    ip = ipaddress.ip_address(value)
    if ip.version == 6:
        embedded = ip.ipv4_mapped or ip.sixtofour
        if embedded is None and ip in ipaddress.ip_network("64:ff9b::/96"):
            embedded = ipaddress.ip_address(int(ip) & 0xFFFFFFFF)
        if embedded is not None:
            ip = embedded
    return ip.is_global and not ip.is_multicast


def resolve_public(host: str, port: int) -> str:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as exc:
        raise TargetError(f"Could not resolve {host}.") from exc
    addresses = [info[4][0] for info in infos]
    if not addresses or not all(is_public_ip(a) for a in addresses):
        raise TargetError("Private, local and reserved network addresses cannot be scanned.")
    # Prefer IPv4: many home networks advertise IPv6 without routing it.
    return sorted(addresses, key=lambda a: ":" in a)[0]


class _PinnedHTTP(http.client.HTTPConnection):
    def __init__(self, host, ip, port, timeout):
        super().__init__(host, port, timeout=timeout)
        self._ip = ip

    def connect(self):
        self.sock = socket.create_connection((self._ip, self.port), self.timeout)


class _PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, ip, port, timeout, context):
        super().__init__(host, port, timeout=timeout, context=context)
        self._ip, self._ctx = ip, context

    def connect(self):
        raw = socket.create_connection((self._ip, self.port), self.timeout)
        self.sock = self._ctx.wrap_socket(raw, server_hostname=self.host)


def unverified_context() -> ssl.SSLContext:
    """Only used to *inspect* a site whose certificate already failed validation."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


@dataclass
class Response:
    url: str
    status: int
    headers: dict[str, str]
    cookies: list[str]
    body: str
    chain: list[str]
    tls_verified: bool


def _request_once(target: Target, timeout: float, verify: bool):
    ip = resolve_public(target.host, target.port)
    if target.scheme == "https":
        ctx = ssl.create_default_context() if verify else unverified_context()
        conn = _PinnedHTTPS(target.host, ip, target.port, timeout, ctx)
    else:
        conn = _PinnedHTTP(target.host, ip, target.port, timeout)
    try:
        conn.request("GET", target.path, headers={
            "User-Agent": USER_AGENT, "Accept": "text/html,*/*;q=0.8",
            "Accept-Encoding": "identity", "Connection": "close",
        })
        resp = conn.getresponse()
        deadline = time.monotonic() + timeout
        chunks, size = [], 0
        while size < MAX_BODY and time.monotonic() < deadline:
            chunk = resp.read1(min(65536, MAX_BODY - size))
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
        headers: dict[str, str] = {}
        for key, value in resp.getheaders():
            key = key.lower()
            headers[key] = f"{headers[key]}, {value}" if key in headers else value
        cookies = resp.headers.get_all("Set-Cookie") or []
        return resp.status, headers, cookies, b"".join(chunks).decode("utf-8", "replace")
    finally:
        conn.close()


def fetch(url: str, timeout: float = 8.0, follow: bool = True) -> Response:
    target, chain, verified = parse_target(url), [], True
    for _ in range(MAX_REDIRECTS + 1):
        chain.append(target.url)
        try:
            status, headers, cookies, body = _request_once(target, timeout, True)
        except ssl.SSLError:
            verified = False
            status, headers, cookies, body = _request_once(target, timeout, False)
        location = headers.get("location")
        if follow and status in (301, 302, 303, 307, 308) and location:
            target = parse_target(urljoin(target.url, location))
            continue
        return Response(target.url, status, headers, cookies, body, chain, verified)
    raise TargetError("Too many redirects.")
