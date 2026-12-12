"""The only outbound HTTP client. Enforces the SSRF policy (docs/SECURITY.md).

- http/https only, no userinfo;
- the host is resolved once; if ANY address is not public the request is refused;
- the connection goes to the vetted IP (URL rewritten) with the original Host header and
  TLS SNI/verification against the original hostname, so DNS rebinding cannot swap targets;
- redirects are followed manually (max 3) and every hop is re-validated; credentials are
  dropped on cross-origin hops;
- no proxies from the environment, a fresh client per request, bounded time and size.
"""

import asyncio
import ipaddress
import json
import socket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any

import httpx

MAX_RESPONSE_BYTES = 1024 * 1024
MAX_REQUEST_BYTES = 256 * 1024
MAX_REDIRECTS = 3
REDACTED = "[REDACTED]"

Resolver = Callable[[str, int], Awaitable[list[str]]]

_BLOCKED_NETWORKS = [
    ipaddress.ip_network(n)
    for n in ("169.254.0.0/16", "2002::/16", "2001::/32", "100.64.0.0/10", "fc00::/7")
]
_SENSITIVE_EXACT = {"authorization", "proxy-authorization", "cookie", "set-cookie"}
_SENSITIVE_PARTS = ("token", "key", "secret")
_REDIRECT_STATUSES = {301, 302, 303, 307, 308}


class HttpError(Exception):
    """Failure of an outbound request. `retryable` follows the engine's retry policy."""

    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


@dataclass(frozen=True, slots=True)
class HttpResponse:
    status: int
    headers: dict[str, str]
    body: Any
    url: str


async def system_resolver(host: str, port: int) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


def is_public_ip(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if not ip.is_global or ip.is_multicast:
        return False
    return not any(ip in net for net in _BLOCKED_NETWORKS if net.version == ip.version)


def redact_headers(headers: dict[str, str]) -> dict[str, str]:
    return {k: REDACTED if is_sensitive_header(k) else v for k, v in headers.items()}


def is_sensitive_header(name: str) -> bool:
    lowered = name.lower()
    return lowered in _SENSITIVE_EXACT or any(p in lowered for p in _SENSITIVE_PARTS)


async def vet_url(url: httpx.URL, *, allow_private: bool, resolver: Resolver) -> str:
    """Validate the URL and return the IP to connect to."""
    if url.scheme not in {"http", "https"}:
        raise HttpError("invalid_url", f"Scheme '{url.scheme}' is not allowed; use http or https")
    if url.userinfo:
        raise HttpError("invalid_url", "Credentials in the URL are not allowed; use headers")
    if not url.host:
        raise HttpError("invalid_url", "URL has no host")
    port = url.port or (443 if url.scheme == "https" else 80)
    try:
        addresses = await resolver(url.host, port)
    except (OSError, UnicodeError) as exc:
        raise HttpError(
            "connection_error", f"Could not resolve '{url.host}'", retryable=True
        ) from exc
    if not addresses:
        raise HttpError("connection_error", f"Could not resolve '{url.host}'", retryable=True)
    try:
        public = [is_public_ip(a) for a in addresses]
    except ValueError as exc:
        raise HttpError("ssrf_blocked", "Resolved address is not an IP") from exc
    if not allow_private and not all(public):
        raise HttpError("ssrf_blocked", f"'{url.host}' resolves to a private or reserved address")
    return addresses[0]


def _parse_url(raw: str) -> httpx.URL:
    try:
        return httpx.URL(raw)
    except (httpx.InvalidURL, TypeError, ValueError) as exc:
        raise HttpError("invalid_url", "URL is not valid") from exc


def _origin(url: httpx.URL) -> tuple[str, str, int | None]:
    return (url.scheme, url.host, url.port)


async def request(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    params: dict[str, str] | None = None,
    content: bytes | None = None,
    timeout_s: float = 10.0,
    follow_redirects: bool = False,
    allow_private: bool = False,
    resolver: Resolver = system_resolver,
) -> HttpResponse:
    if content is not None and len(content) > MAX_REQUEST_BYTES:
        raise HttpError("request_too_large", f"Request body exceeds {MAX_REQUEST_BYTES} bytes")
    current = _parse_url(url)
    if params:
        current = current.copy_merge_params(params)
    hdrs = dict(headers or {})
    timeout = httpx.Timeout(connect=5.0, read=timeout_s, write=10.0, pool=5.0)
    try:
        async with asyncio.timeout(timeout_s + 15.0):
            for _hop in range(MAX_REDIRECTS + 1):
                response = await _send_once(
                    method, current, hdrs, content, timeout, allow_private, resolver
                )
                location = response.headers.get("location")
                if not (follow_redirects and response.status in _REDIRECT_STATUSES and location):
                    return response
                target = current.join(location)
                if _origin(target) != _origin(current):
                    hdrs = {k: v for k, v in hdrs.items() if not is_sensitive_header(k)}
                if response.status == HTTPStatus.SEE_OTHER or (
                    response.status in {301, 302} and method not in {"GET", "HEAD"}
                ):
                    method, content = "GET", None
                    hdrs = {k: v for k, v in hdrs.items() if k.lower() != "content-type"}
                current = target
            raise HttpError("too_many_redirects", f"More than {MAX_REDIRECTS} redirects")
    except TimeoutError as exc:
        raise HttpError("timeout", "The request timed out", retryable=True) from exc


async def _send_once(
    method: str,
    url: httpx.URL,
    headers: dict[str, str],
    content: bytes | None,
    limits: httpx.Timeout,
    allow_private: bool,
    resolver: Resolver,
) -> HttpResponse:
    ip = await vet_url(url, allow_private=allow_private, resolver=resolver)
    host_header = url.host if url.port is None else f"{url.host}:{url.port}"
    wire_url = url.copy_with(host=ip)
    extensions = {"sni_hostname": url.host} if url.scheme == "https" else {}
    try:
        async with (
            httpx.AsyncClient(trust_env=False, timeout=limits, follow_redirects=False) as client,
            client.stream(
                method,
                wire_url,
                headers={**headers, "Host": host_header},
                content=content,
                extensions=extensions,
            ) as resp,
        ):
            body = bytearray()
            async for chunk in resp.aiter_bytes():
                body.extend(chunk)
                if len(body) > MAX_RESPONSE_BYTES:
                    raise HttpError(
                        "response_too_large", f"Response exceeds {MAX_RESPONSE_BYTES} bytes"
                    )
            return HttpResponse(
                status=resp.status_code,
                headers=dict(resp.headers),
                body=_decode(bytes(body), resp.headers.get("content-type", ""), resp.encoding),
                url=str(url),
            )
    except httpx.TimeoutException as exc:
        raise HttpError("timeout", "The request timed out", retryable=True) from exc
    except httpx.TransportError as exc:
        raise HttpError(
            "connection_error", f"Connection failed: {type(exc).__name__}", retryable=True
        ) from exc


def _decode(raw: bytes, content_type: str, encoding: str | None) -> Any:
    text = raw.decode(encoding or "utf-8", errors="replace")
    if "json" in content_type.lower() and text.strip():
        try:
            return json.loads(text)
        except ValueError:
            return text
    return text
