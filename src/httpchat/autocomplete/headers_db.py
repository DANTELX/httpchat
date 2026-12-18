"""Catalog of standard IANA HTTP request headers and context-aware value hints."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HeaderSpec:
    """Standard HTTP header entry with short description."""

    name: str
    description: str


HEADER_CATALOG: tuple[HeaderSpec, ...] = (
    HeaderSpec("Accept", "Media types acceptable for the response"),
    HeaderSpec("Accept-Charset", "Character encodings acceptable in response"),
    HeaderSpec("Accept-Encoding", "Compression algorithms understood by client"),
    HeaderSpec("Accept-Language", "Preferred natural languages for response"),
    HeaderSpec("Access-Control-Request-Headers", "CORS preflight requested headers"),
    HeaderSpec("Access-Control-Request-Method", "CORS preflight HTTP method"),
    HeaderSpec("Authorization", "Credentials for authenticating with server"),
    HeaderSpec("Cache-Control", "Directives for caching mechanisms"),
    HeaderSpec("Connection", "Control options for current connection"),
    HeaderSpec("Content-Disposition", "Presentation style or filename for payload"),
    HeaderSpec("Content-Encoding", "Compression encoding applied to request body"),
    HeaderSpec("Content-Language", "Natural language of the request body"),
    HeaderSpec("Content-Length", "Byte length of the request body"),
    HeaderSpec("Content-Type", "Media type of the request body"),
    HeaderSpec("Cookie", "Stored HTTP cookies sent to the server"),
    HeaderSpec("Date", "Origination date and time of the message"),
    HeaderSpec("DNT", "Do Not Track preference"),
    HeaderSpec("Expect", "Particular server behaviors required by client"),
    HeaderSpec("Forwarded", "Client-facing proxy chain information"),
    HeaderSpec("From", "Email address of human user making request"),
    HeaderSpec("Host", "Domain name and optional port of target server"),
    HeaderSpec("Idempotency-Key", "Unique key ensuring safe retry of mutation"),
    HeaderSpec("If-Match", "Conditional request matching an ETag"),
    HeaderSpec("If-Modified-Since", "Conditional request if resource changed"),
    HeaderSpec("If-None-Match", "Conditional request when ETag does not match"),
    HeaderSpec("If-Range", "Conditional range request if entity unchanged"),
    HeaderSpec("If-Unmodified-Since", "Conditional request if resource unchanged"),
    HeaderSpec("Max-Forwards", "Limit number of proxies/gateways for TRACE/OPTIONS"),
    HeaderSpec("Origin", "Origin scheme, host, and port initiating request"),
    HeaderSpec("Pragma", "Implementation-specific backwards-compat cache header"),
    HeaderSpec("Prefer", "Optional server behaviors preferred by client"),
    HeaderSpec("Proxy-Authorization", "Credentials for authenticating to a proxy"),
    HeaderSpec("Range", "Byte range of resource requested"),
    HeaderSpec("Referer", "Previous page URL linking to requested resource"),
    HeaderSpec("TE", "Transfer encodings client is willing to accept"),
    HeaderSpec("Traceparent", "W3C distributed tracing parent context"),
    HeaderSpec("Tracestate", "W3C distributed tracing vendor state"),
    HeaderSpec("Upgrade", "Ask server to upgrade connection protocol"),
    HeaderSpec("User-Agent", "Client software identifier string"),
    HeaderSpec("Via", "Intermediate proxies/gateways traversed"),
    HeaderSpec("Warning", "Additional information about status/transformation"),
    HeaderSpec("X-Api-Key", "API key credential header"),
    HeaderSpec("X-Correlation-ID", "Request correlation identifier for tracing"),
    HeaderSpec("X-CSRF-Token", "Cross-Site Request Forgery protection token"),
    HeaderSpec("X-Forwarded-For", "Originating client IP behind proxy"),
    HeaderSpec("X-Forwarded-Host", "Original Host header requested by client"),
    HeaderSpec("X-Forwarded-Proto", "Original protocol (http/https) behind proxy"),
    HeaderSpec("X-Requested-With", "Indicates AJAX/XMLHttpRequest origin"),
)

_COMMON_MIME_TYPES: tuple[HeaderSpec, ...] = (
    HeaderSpec("application/json", "JSON payload"),
    HeaderSpec("application/x-www-form-urlencoded", "URL-encoded form fields"),
    HeaderSpec("multipart/form-data", "Multipart file/field upload"),
    HeaderSpec("text/plain", "Plain UTF-8 text"),
    HeaderSpec("text/html", "HTML document"),
    HeaderSpec("application/xml", "XML document"),
    HeaderSpec("application/octet-stream", "Raw binary stream"),
    HeaderSpec("application/pdf", "PDF document"),
    HeaderSpec("application/graphql", "GraphQL query payload"),
    HeaderSpec("*/*", "Any media type"),
)

HEADER_VALUE_HINTS: dict[str, tuple[HeaderSpec, ...]] = {
    "content-type": _COMMON_MIME_TYPES,
    "accept": _COMMON_MIME_TYPES,
    "authorization": (
        HeaderSpec("Bearer ", "OAuth 2.0 / JWT bearer token"),
        HeaderSpec("Basic ", "Base64-encoded user:password credentials"),
        HeaderSpec("ApiKey ", "API key token scheme"),
        HeaderSpec("Digest ", "HTTP Digest authentication"),
    ),
    "proxy-authorization": (
        HeaderSpec("Basic ", "Proxy Basic authentication"),
        HeaderSpec("Bearer ", "Proxy Bearer token"),
    ),
    "cache-control": (
        HeaderSpec("no-cache", "Revalidate with origin before using cached copy"),
        HeaderSpec("no-store", "Do not store request or response in any cache"),
        HeaderSpec("max-age=0", "Treat cached response as immediately stale"),
        HeaderSpec("must-revalidate", "Strict freshness revalidation"),
    ),
    "accept-encoding": (
        HeaderSpec("gzip, deflate, br", "Standard modern compression"),
        HeaderSpec("gzip", "Gzip compression"),
        HeaderSpec("br", "Brotli compression"),
        HeaderSpec("identity", "No compression"),
    ),
    "accept-language": (
        HeaderSpec("en-US,en;q=0.9", "US English preferred"),
        HeaderSpec("*", "Any language"),
    ),
    "connection": (
        HeaderSpec("keep-alive", "Keep persistent TCP connection open"),
        HeaderSpec("close", "Close connection after response"),
    ),
    "prefer": (
        HeaderSpec("return=representation", "Return full updated resource"),
        HeaderSpec("return=minimal", "Return minimal response body"),
        HeaderSpec("respond-async", "Process request asynchronously"),
    ),
    "user-agent": (
        HeaderSpec("httpchat/0.1.0", "Default httpchat client identifier"),
        HeaderSpec("curl/8.5.0", "Emulate curl User-Agent"),
    ),
}
