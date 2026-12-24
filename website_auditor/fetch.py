"""Small HTTP client: validate and pin public destinations before every GET."""
from __future__ import annotations

import http.client
import ipaddress
import re
import socket
import ssl
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

MAX_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 3
USER_AGENT = 'WebsiteAuditor/1.0 (read-only website quality audit)'


class FetchError(Exception):
    """The request could not be completed safely; no site-failure claim."""


@dataclass(frozen=True)
class Response:
    url: str
    status: int | None
    content_type: str = ''
    body: bytes = b''
    elapsed_ms: int | None = None
    error: str | None = None
    redirects: int = 0

    def evidence(self, include_url_paths: bool = False) -> dict:
        return {'url': self.url if include_url_paths else redact_url_path(self.url),
                'status': self.status, 'content_type': self.safe_media_type,
                'bytes_read': len(self.body), 'elapsed_ms': self.elapsed_ms,
                'redirects': self.redirects, 'error': self.error}

    @property
    def media_type(self) -> str:
        return self.content_type.split(';', 1)[0].strip().lower()

    @property
    def safe_media_type(self) -> str:
        # Never copy arbitrary remote header parameters or custom subtypes to shared reports.
        value = self.media_type
        if value in {'text/html', 'application/xhtml+xml', 'text/plain',
                     'text/xml', 'application/xml', 'application/json',
                     'application/octet-stream', 'text/css', 'text/javascript',
                     'application/javascript', 'application/pdf', 'image/png',
                     'image/jpeg', 'image/gif', 'image/webp', 'image/svg+xml'}:
            return value
        if value.endswith('+xml'):
            return 'other XML subtype'
        return 'other' if value else ''

    @property
    def ok(self) -> bool:
        return self.error is None and self.status is not None and 200 <= self.status < 300

    def text(self) -> str:
        match = re.search(r'charset\s*=\s*["\']?([\w.-]+)', self.content_type, re.I)
        encoding = match.group(1) if match else 'utf-8-sig'
        try:
            return self.body.decode(encoding, errors='replace')
        except (LookupError, UnicodeError):
            return self.body.decode('utf-8-sig', errors='replace')


def normalize_url(value: str) -> str:
    """Accept absolute public HTTP(S) URLs only. Do not take secrets in URLs."""
    if not isinstance(value, str) or not value or len(value) > 2048:
        raise FetchError('URL is empty or too long.')
    if any(ord(ch) <= 32 or ord(ch) == 127 for ch in value) or '\\' in value:
        raise FetchError('Whitespace, controls and backslashes are not allowed in URLs.')
    try:
        parts = urlsplit(value)
        port = parts.port
        host = parts.hostname
    except ValueError:
        raise FetchError('Malformed URL.') from None
    scheme = parts.scheme.lower()
    if scheme not in {'http', 'https'} or not host or parts.username is not None or parts.password is not None:
        raise FetchError('Use an absolute http:// or https:// URL without credentials.')
    if '?' in value.split('#', 1)[0] or parts.query:
        raise FetchError('Query strings are not accepted (avoid tracking tokens and secrets).')
    if parts.fragment or '#' in value:
        raise FetchError('Remove the URL fragment before auditing.')
    expected_port = 443 if scheme == 'https' else 80
    if port is not None and port != expected_port:
        raise FetchError('Only standard HTTP(S) ports 80 and 443 are supported.')
    host = host.rstrip('.').lower()
    if '%' in host or host == 'localhost' or host.endswith('.localhost') or host.endswith('.local'):
        raise FetchError('Only globally routable public hosts are allowed.')
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        if ':' in host:
            raise FetchError('Malformed IP address.') from None
        try:
            host = host.encode('idna').decode('ascii')
        except UnicodeError:
            raise FetchError('Invalid hostname.') from None
        labels = host.split('.')
        if len(host) > 253 or len(labels) < 2 or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', x) for x in labels):
            raise FetchError('Only fully qualified public hostnames are supported.')
    else:
        if not public_ip(address):
            raise FetchError('Non-public IP destinations are not allowed.')
    netloc = f'[{host}]' if ':' in host else host
    path = quote(parts.path or '/', safe="/%:@!$&'()*+,;=-._~")
    return urlunsplit((scheme, netloc, path, '', ''))


def redact_url_path(url: str) -> str:
    """Share-safe origin and well-known crawl file only; never reveal arbitrary path/query."""
    if url == '[rejected input]':
        return url
    try:
        checked = normalize_url(url)
        parts = urlsplit(checked)
    except FetchError:
        return '[rejected input]'
    path = parts.path if parts.path in {'/', '/robots.txt', '/sitemap.xml'} else '/[path-redacted]'
    return urlunsplit((parts.scheme, parts.netloc, path, '', ''))


def public_ip(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    # Explicitly exclude multicast and reserved IPs even when is_global is true.
    if isinstance(address, ipaddress.IPv6Address):
        # Reject address-translation/tunneling ranges rather than assuming a
        # globally marked IPv6 address always maps to a public destination.
        if address.ipv4_mapped or address.sixtofour or address.teredo or address.is_site_local:
            return False
        if any(address in ipaddress.ip_network(n) for n in ('64:ff9b::/96','64:ff9b:1::/48','::/96')):
            return False
    return (address.is_global and not address.is_multicast and not address.is_reserved
            and not address.is_loopback and not address.is_link_local
            and not address.is_unspecified and not address.is_private)


def public_addresses(host: str, port: int) -> list[str]:
    try:
        records = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        raise FetchError('DNS lookup failed.') from None
    addresses = list(dict.fromkeys(row[4][0] for row in records))
    try:
        if not addresses or any(not public_ip(ipaddress.ip_address(a)) for a in addresses):
            raise FetchError('DNS returned a non-public destination; request blocked.')
    except ValueError:
        raise FetchError('Invalid DNS address.') from None
    return addresses


def comparable_host(url: str) -> str:
    host = urlsplit(url).hostname or ''
    return host.removeprefix('www.')


def destination_for_redirect(current: str, location: str) -> str:
    # A www/apex alias is allowed, not an arbitrary third-party redirect.
    target = normalize_url(urljoin(current, location))
    if comparable_host(target) != comparable_host(current):
        raise FetchError('Cross-domain redirect not followed.')
    if urlsplit(current).scheme == 'https' and urlsplit(target).scheme != 'https':
        raise FetchError('HTTPS downgrade redirect not followed.')
    return target


def _connection(url: str, timeout: float) -> http.client.HTTPConnection:
    parts = urlsplit(url)
    host = parts.hostname or ''
    port = 443 if parts.scheme == 'https' else 80
    pinned = public_addresses(host, port)[0]
    # Dial the checked numeric address, so DNS cannot change the destination
    # between validation and connection. Preserve the hostname for SNI and Host.
    conn: http.client.HTTPConnection
    if parts.scheme == 'https':
        conn = http.client.HTTPSConnection(host, port, timeout=timeout,
                                           context=ssl.create_default_context())
    else:
        conn = http.client.HTTPConnection(host, port, timeout=timeout)
    def dial(_address, timeout=timeout, source_address=None):
        return socket.create_connection((pinned, port), timeout=timeout,
                                        source_address=source_address)
    conn._create_connection = dial  # http.client uses this in connect().
    return conn


def fetch(url: str, timeout: float = 10.0) -> Response:
    """At most four sequential GETs including redirects. Never follows links."""
    start = time.monotonic()
    current = url
    redirects = 0
    status = None
    content_type = ''
    try:
        current = normalize_url(url)
        for redirects in range(MAX_REDIRECTS + 1):
            conn = _connection(current, timeout)
            try:
                conn.request('GET', urlsplit(current).path or '/', headers={
                    'User-Agent': USER_AGENT, 'Accept': 'text/html,text/plain,application/xml,text/xml;q=0.9,*/*;q=0.1',
                    'Accept-Encoding': 'identity', 'Connection': 'close'})
                reply = conn.getresponse()
                status = reply.status
                content_type = reply.getheader('Content-Type', '')[:130]
                if status in {301, 302, 303, 307, 308}:
                    if redirects >= MAX_REDIRECTS:
                        raise FetchError('Redirect limit reached.')
                    location = reply.getheader('Location')
                    if not location:
                        raise FetchError('Redirect has no Location header.')
                    current = destination_for_redirect(current, location)
                    continue
                if reply.getheader('Content-Encoding', 'identity').strip().lower() not in {'', 'identity'}:
                    raise FetchError('Unexpected compressed response; body not inspected.')
                length = reply.getheader('Content-Length')
                if length and length.isdigit() and int(length) > MAX_BYTES:
                    raise FetchError('Response exceeds the 2 MiB inspection limit.')
                body = bytearray()
                # Bound total download time and body size, including slow streams.
                deadline = time.monotonic() + timeout
                while len(body) <= MAX_BYTES:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise FetchError('Response body timed out.')
                    if conn.sock is not None:
                        conn.sock.settimeout(min(timeout, remaining))
                    chunk = reply.read1(min(65536, MAX_BYTES + 1 - len(body)))
                    if not chunk:
                        break
                    body.extend(chunk)
                if len(body) > MAX_BYTES:
                    raise FetchError('Response exceeds the 2 MiB inspection limit.')
                return Response(current, status, content_type, bytes(body),
                                round((time.monotonic() - start) * 1000), redirects=redirects)
            finally:
                conn.close()
        raise FetchError('Redirect limit reached.')
    except (FetchError, OSError, http.client.HTTPException, ValueError) as exc:
        # Avoid leaking hostnames, response content, credentials, OS internals.
        detail = str(exc) if isinstance(exc, FetchError) else type(exc).__name__ + ': request failed.'
        safe_url = current if current != url or _safe_to_display(url) else '[rejected input]'
        return Response(safe_url, status, content_type, elapsed_ms=round((time.monotonic()-start)*1000),
                        error=detail, redirects=redirects)


def _safe_to_display(url: str) -> bool:
    try:
        normalize_url(url)
        return True
    except FetchError:
        return False


def fixture_responses(folder: Path) -> dict[str, Response]:
    """Offline test files only: no HTTP requests and no localhost exception."""
    root = folder.resolve(strict=True)
    if not root.is_dir():
        raise FetchError('Fixture path must be a directory.')
    files = {'page': ('index.html', 'text/html; charset=utf-8', '/'),
             'robots': ('robots.txt', 'text/plain; charset=utf-8', '/robots.txt'),
             'sitemap': ('sitemap.xml', 'application/xml; charset=utf-8', '/sitemap.xml')}
    results = {}
    for kind, (name, mime, path) in files.items():
        url = 'https://demo.example' + path
        path_obj = root / name
        if path_obj.is_symlink():
            results[kind] = Response(url, None, error='Fixture symlinks are not read.')
        elif not path_obj.is_file():
            results[kind] = Response(url, 404, mime)
        elif path_obj.stat().st_size > MAX_BYTES:
            results[kind] = Response(url, None, error='Fixture exceeds the 2 MiB inspection limit.')
        else:
            with path_obj.open('rb') as handle:
                body = handle.read(MAX_BYTES + 1)
            results[kind] = (Response(url, 200, mime, body) if len(body) <= MAX_BYTES else
                             Response(url, None, error='Fixture exceeds the 2 MiB inspection limit.'))
    return results
