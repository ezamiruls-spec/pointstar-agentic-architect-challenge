import socket
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
import urllib3

from web_scraper import __main__ as cli
from web_scraper import fetch
from web_scraper.pipeline import process
from web_scraper.summarize import OfflineProvider


FIXTURES = Path(__file__).resolve().parents[1] / "data" / "fixtures"


def dns_addresses(*addresses):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443)) for address in addresses]


def response(status=200, headers=None, body=b"<main>Sample</main>"):
    result = Mock(status=status, headers=headers if headers is not None else {"Content-Type": "text/html"})
    result.read.side_effect = lambda amount, **kwargs: body[:amount]
    return result


@pytest.fixture
def transport(monkeypatch):
    dns = Mock(return_value=dns_addresses("93.184.215.14"))
    monkeypatch.setattr(fetch.socket, "getaddrinfo", dns)
    pool = Mock()
    manager = Mock()
    manager.__enter__ = Mock(return_value=pool)
    manager.__exit__ = Mock(return_value=False)
    connect = Mock(return_value=manager)
    monkeypatch.setattr(fetch, "_pool", connect)
    return dns, pool, connect


@pytest.mark.parametrize("url", [
    "file:///etc/passwd", "ftp://example.com/", "https://name:secret@example.com/",
    "https://example.com:8443/", "http://example.com:0/", "https://[::1",
    "http://example.com/with space", "http://example.com/\\bad",
])
def test_unsafe_url_syntax_is_rejected_before_connecting(transport, url):
    _, pool, _ = transport
    with pytest.raises(fetch.FetchError):
        fetch.fetch_html(url)
    pool.urlopen.assert_not_called()


@pytest.mark.parametrize(
    "address", ["127.0.0.1", "10.0.0.1", "169.254.169.254", "::1", "fd00::1", "fec0::1", "224.0.0.1"],
)
def test_nonpublic_dns_destination_is_rejected(transport, address):
    dns, pool, _ = transport
    dns.return_value = dns_addresses("93.184.215.14", address)
    with pytest.raises(fetch.FetchError, match="non-public"):
        fetch.fetch_html("https://example.com/")
    pool.urlopen.assert_not_called()


def test_unsafe_redirect_is_validated_before_following(transport):
    dns, pool, connect = transport
    dns.side_effect = [dns_addresses("93.184.215.14"), dns_addresses("127.0.0.1")]
    first = response(302, {"Location": "http://localhost/private"})
    pool.urlopen.return_value = first
    with pytest.raises(fetch.FetchError, match="non-public"):
        fetch.fetch_html("https://example.com/")
    assert connect.call_count == pool.urlopen.call_count == 1
    first.close.assert_called_once()


def test_redirect_limit_and_relative_location(transport):
    _, pool, _ = transport
    pool.urlopen.side_effect = [
        response(302, {"Location": "/next"}), response(302, {"Location": "/again"}),
    ]
    with pytest.raises(fetch.FetchError, match="redirect limit"):
        fetch.fetch_html("https://example.com/start", max_redirects=1)
    assert [call.args[1] for call in pool.urlopen.call_args_list] == ["/start", "/next"]


def test_fetch_pins_dns_ip_and_preserves_tls_hostname(monkeypatch):
    monkeypatch.setattr(fetch.socket, "getaddrinfo", Mock(return_value=dns_addresses("93.184.215.14")))
    https_pool = Mock()
    monkeypatch.setattr(fetch.urllib3, "HTTPSConnectionPool", https_pool)
    destination = fetch.resolve_destination("https://example.com/article")
    fetch._pool(destination)
    https_pool.assert_called_once_with(
        "93.184.215.14", port=443, server_hostname="example.com",
        assert_hostname="example.com", cert_reqs="CERT_REQUIRED",
    )


def test_success_uses_explicit_timeouts_and_bounded_read(transport):
    _, pool, _ = transport
    page = response(headers={"Content-Type": "text/html; charset=utf-8"})
    pool.urlopen.return_value = page
    actual = fetch.fetch_html("https://example.com/article?q=value", max_bytes=50)
    assert actual == fetch.HtmlPage(b"<main>Sample</main>", "utf-8")
    call = pool.urlopen.call_args
    assert call.args == ("GET", "/article?q=value")
    assert call.kwargs["headers"]["Host"] == "example.com"
    assert call.kwargs["timeout"].connect_timeout == 3
    assert call.kwargs["timeout"].read_timeout == 5
    assert all(call.kwargs[key] is False for key in ("retries", "redirect", "preload_content"))
    page.read.assert_called_once_with(51, decode_content=False)
    page.close.assert_called_once()


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        (response(503), "HTTP 503"),
        (response(headers={"Content-Type": "application/pdf"}), "HTML content type"),
        (response(headers={"Content-Type": "text/html", "Content-Encoding": "gzip"}), "unsupported content encoding"),
    ],
)
def test_http_status_and_unsupported_content(transport, reply, message):
    _, pool, _ = transport
    pool.urlopen.return_value = reply
    with pytest.raises(fetch.FetchError, match=message):
        fetch.fetch_html("https://example.com/")


@pytest.mark.parametrize("declare_size", [True, False])
def test_response_size_limit_checks_header_and_actual_body(transport, declare_size):
    _, pool, _ = transport
    headers = {"Content-Type": "text/html"}
    if declare_size:
        headers["Content-Length"] = "100"
    reply = response(headers=headers, body=b"x" * 100)
    pool.urlopen.return_value = reply
    with pytest.raises(fetch.FetchError, match="byte limit"):
        fetch.fetch_html("https://example.com/", max_bytes=50)
    if declare_size:
        reply.read.assert_not_called()
    else:
        reply.read.assert_called_once_with(51, decode_content=False)


@pytest.mark.parametrize(
    ("error", "message"),
    [(urllib3.exceptions.ReadTimeoutError(None, "/", "secret"), "timed out"),
     (urllib3.exceptions.ProtocolError("secret"), "connection or response failed")],
)
def test_transport_errors_are_sanitized(transport, error, message, caplog):
    _, pool, _ = transport
    pool.urlopen.side_effect = error
    with caplog.at_level("DEBUG"):
        result = process("https://example.com/?token=query-secret", OfflineProvider())
    assert result.summary is None
    assert message in result.error
    assert "secret" not in result.error
    assert "secret" not in caplog.text


def test_offline_cli_executes_without_network_or_key(monkeypatch, capsys):
    monkeypatch.setenv("POINTSTAR_PROVIDER", "mock")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setattr(socket, "getaddrinfo", Mock(side_effect=AssertionError("Unexpected DNS")))
    monkeypatch.setattr(cli, "create_provider", Mock(side_effect=AssertionError("Unexpected live provider")))
    monkeypatch.setattr(sys, "argv", [
        "web_scraper", "--fixture", str(FIXTURES / "simple.html"), "--max-words", "10",
    ])
    assert cli.main() == 0
    summary = capsys.readouterr().out
    assert "Community reading room" in summary
    assert len(summary.split()) <= 10
