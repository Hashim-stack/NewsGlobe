"""Outbound fetching for admin-supplied feed URLs, with SSRF protection."""
import ipaddress
import socket
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import httpx

from .config import env

MAX_BYTES = 5 * 1024 * 1024


def check_url(url):
    p = urlsplit(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError("Only http(s) URLs are allowed")
    if p.username or p.password:
        raise ValueError("URLs with credentials are not allowed")
    if env("ALLOW_PRIVATE_FEEDS") == "1":  # tests and local fixtures only
        return
    try:
        infos = socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80))
    except OSError:
        raise ValueError(f"Cannot resolve host {p.hostname}")
    for info in infos:
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise ValueError("URL resolves to a private or reserved address")


def fetch(url, timeout=15):
    headers = {"User-Agent": "NewsGlobe/1.0 (+RSS reader)", "Accept": "application/rss+xml, application/xml, */*"}
    with httpx.Client(timeout=timeout, headers=headers, follow_redirects=False) as client:
        for _ in range(5):
            check_url(url)  # re-checked on every redirect hop
            with client.stream("GET", url) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers["location"])
                    continue
                r.raise_for_status()
                data = bytearray()
                for chunk in r.iter_bytes():
                    data += chunk
                    if len(data) > MAX_BYTES:
                        raise ValueError("Feed is larger than 5 MB")
                return bytes(data)
        raise ValueError("Too many redirects")


def canonical_url(url):
    p = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in ("fbclid", "gclid", "at_medium", "at_campaign")]
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path.rstrip("/") or "/", urlencode(query), ""))
