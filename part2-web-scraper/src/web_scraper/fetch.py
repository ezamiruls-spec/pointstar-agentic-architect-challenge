"""Bounded HTML fetching from public HTTP and HTTPS destinations."""

import ipaddress
import logging
import re
import socket
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

import urllib3


MAX_BYTES = 2_000_000
_REDIRECTS = {301, 302, 303, 307, 308}
_HTML_TYPES = {"text/html", "application/xhtml+xml"}
# urllib3 debug logs can include the complete request target, including its query.
logging.getLogger("urllib3.connectionpool").setLevel(logging.WARNING)


class FetchError(ValueError):
    """A URL, transport, or response failure with a sanitized message."""


@dataclass(frozen=True)
class HtmlPage:
    content: bytes
    encoding: str | None = None


@dataclass(frozen=True)
class Destination:
    scheme: str
    hostname: str
    port: int
    address: str
    target: str


def resolve_destination(url: str) -> Destination:
    """Validate the URL and pin a public address for this request."""
    if len(url) > 4096 or any(char.isspace() or ord(char) < 32 for char in url) or "\\" in url:
        raise FetchError("Invalid website URL.")
    try:
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username is not None:
            raise FetchError("Use a public HTTP or HTTPS URL without embedded credentials.")
        hostname = parts.hostname.rstrip(".").encode("idna").decode("ascii")
        if not hostname or "%" in hostname:
            raise FetchError("Invalid website hostname.")
        standard_port = 443 if parts.scheme == "https" else 80
        port = standard_port if parts.port is None else parts.port
        if port != standard_port:
            raise FetchError("Use the standard port for the URL scheme.")
        records = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except FetchError:
        raise
    except (OSError, ValueError, UnicodeError):
        raise FetchError("Invalid website URL or DNS lookup failed.") from None

    addresses = [ipaddress.ip_address(record[4][0]) for record in records]
    if not addresses or any(
        not address.is_global or address.is_multicast or address.is_reserved
        or getattr(address, "is_site_local", False)
        or getattr(address, "scope_id", None) is not None
        for address in addresses
    ):
        raise FetchError("The website resolves to a non-public or unsupported address.")
    # IPv6 transition mechanisms can encode an IPv4 address behind a tunnel.
    if any(
        address.version == 6 and (address.sixtofour or address.teredo or address.ipv4_mapped)
        for address in addresses
    ):
        raise FetchError("The website resolves to an unsupported transition address.")

    path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
    if parts.query:
        path += "?" + quote(parts.query, safe="/?%:@!$&'()*+,;=-._~")
    return Destination(parts.scheme, hostname, port, str(addresses[0]), path)


def _pool(destination: Destination) -> urllib3.HTTPConnectionPool:
    if destination.scheme == "https":
        return urllib3.HTTPSConnectionPool(
            destination.address, port=destination.port, server_hostname=destination.hostname,
            assert_hostname=destination.hostname, cert_reqs="CERT_REQUIRED",
        )
    return urllib3.HTTPConnectionPool(destination.address, port=destination.port)


def _read_html(response: urllib3.HTTPResponse, max_bytes: int) -> HtmlPage:
    content_type = response.headers.get("Content-Type", "")
    if content_type.split(";", 1)[0].strip().lower() not in _HTML_TYPES:
        raise FetchError("The website did not return an HTML content type.")
    if response.headers.get("Content-Encoding", "identity").strip().lower() != "identity":
        raise FetchError("The website returned an unsupported content encoding.")
    declared = response.headers.get("Content-Length")
    if declared is not None and declared.isascii() and declared.isdecimal():
        digits = declared.lstrip("0") or "0"
        if len(digits) > len(str(max_bytes)) or int(digits) > max_bytes:
            raise FetchError("The HTML response exceeds the byte limit.")
    content = response.read(max_bytes + 1, decode_content=False)
    if len(content) > max_bytes:
        raise FetchError("The HTML response exceeds the byte limit.")
    charset = re.search(r'charset\s*=\s*["\']?([\w.-]+)', content_type, re.I)
    return HtmlPage(content, charset.group(1) if charset else None)


def fetch_html(url: str, *, max_bytes: int = MAX_BYTES, max_redirects: int = 3) -> HtmlPage:
    """Fetch bounded HTML with no automatic redirects, retries, or proxies."""
    current = url
    for hop in range(max_redirects + 1):
        destination = resolve_destination(current)
        host = destination.hostname
        if ":" in host:
            host = f"[{host}]"
        try:
            with _pool(destination) as pool:
                response = pool.urlopen(
                    "GET", destination.target,
                    headers={"Host": host, "Accept-Encoding": "identity",
                             "User-Agent": "PointstarAssessmentScraper/1.0"},
                    timeout=urllib3.Timeout(connect=3, read=5),
                    retries=False, redirect=False, preload_content=False, decode_content=False,
                )
                with closing(response):
                    if response.status in _REDIRECTS:
                        location = response.headers.get("Location")
                        if not location or hop == max_redirects:
                            raise FetchError("Missing redirect destination or redirect limit reached.")
                        try:
                            current = urljoin(current, location)
                        except ValueError:
                            raise FetchError("Invalid redirect destination.") from None
                        continue
                    if not 200 <= response.status < 300:
                        raise FetchError(f"The website returned HTTP {response.status}.")
                    return _read_html(response, max_bytes)
        except urllib3.exceptions.TimeoutError:
            raise FetchError("The website request timed out.") from None
        except (urllib3.exceptions.HTTPError, OSError):
            raise FetchError("The website connection or response failed.") from None
    raise FetchError("Redirect limit reached.")


def read_fixture(path: Path, *, max_bytes: int = MAX_BYTES) -> HtmlPage:
    """Read local HTML only when the caller explicitly selects fixture mode."""
    try:
        with path.open("rb") as stream:
            content = stream.read(max_bytes + 1)
    except OSError:
        raise FetchError("Could not read the local HTML fixture.") from None
    if len(content) > max_bytes:
        raise FetchError("The local HTML fixture exceeds the byte limit.")
    return HtmlPage(content)
