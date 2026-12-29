"""One TLS context for every HTTP client.

A client is created per call, and each new one loads the certificate store. That takes about a second of CPU on
Windows and blocks the event loop, so the context is built once and shared. Certificates are still verified.
"""
from functools import lru_cache

import httpx


@lru_cache
def tls():
    return httpx.create_ssl_context()


def mcp_http_client(headers=None, timeout=None, auth=None) -> httpx.AsyncClient:
    """Like the MCP SDK's own factory, plus the shared TLS context. Redirects stay with the SDK, which keeps the token on its origin."""
    return httpx.AsyncClient(headers=headers, timeout=timeout or httpx.Timeout(30, read=300), auth=auth, verify=tls())
