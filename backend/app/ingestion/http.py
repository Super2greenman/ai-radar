"""Only fetch public HTTP(S). Pin each request to a validated address, retaining Host/SNI."""

import ipaddress
import socket
import threading
import time
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from app.config import cfg

AGENT = "AIRadar/1.0"
MAX_BYTES = 3_000_000
lock = threading.Lock()
slots = {}
robots = {}


class FetchError(Exception):
    pass


def validate_url(url, resolve=True):
    if not url or len(url) > 2000 or any(c in url for c in "\\\r\n\t "):
        raise ValueError("URL 无效")
    parts = urlsplit(url)
    host = parts.hostname
    if (
        parts.scheme not in ("http", "https")
        or not host
        or parts.username is not None
        or parts.port not in (None, 80, 443)
        or "%" in host
    ):
        raise ValueError("仅允许公开 HTTP(S) 地址")
    if host.rstrip(".").endswith(("localhost", ".local", ".internal")):
        raise ValueError("禁止本地地址")
    try:
        addrs = [ipaddress.ip_address(host)]
    except ValueError:
        if not resolve:
            return
        addrs = [
            ipaddress.ip_address(x[4][0])
            for x in socket.getaddrinfo(
                host, parts.port or 443, type=socket.SOCK_STREAM
            )
        ]
    if not addrs or any(
        not a.is_global
        or a.is_multicast
        or getattr(a, "ipv4_mapped", None)
        or getattr(a, "sixtofour", None)
        or a in ipaddress.ip_network("64:ff9b::/96")
        for a in addrs
    ):
        raise ValueError("禁止非公网地址")
    return str(addrs[0])


def throttle(host):
    with lock:
        t = time.monotonic()
        delay = max(0, slots.get(host, 0) - t)
        slots[host] = t + delay + (3.1 if host.endswith("arxiv.org") else 0.5)
    time.sleep(delay)


def permitted(url):
    p = urlsplit(url)
    root = f"{p.scheme}://{p.netloc}"
    if root not in robots or time.time() - robots[root][0] > 3600:
        try:
            data, _, _, _ = request(root + "/robots.txt", {}, False)
        except FetchError as e:
            if str(e) not in ("HTTP 404", "HTTP 410"):
                raise
            data = b""
        robot = RobotFileParser()
        robot.parse(data.decode("utf8", "ignore").splitlines())
        robots[root] = (time.time(), robot)
    if not robots[root][1].can_fetch(AGENT, url):
        raise FetchError("robots.txt 不允许抓取")


def request(url, conditional, check=True, github=False):
    for hop in range(5):
        ip = validate_url(url)
        u = httpx.URL(url)
        if check:
            permitted(url)
        headers = {
            "User-Agent": AGENT,
            "Host": u.netloc.decode(),
            "Accept-Encoding": "identity",
            **conditional,
        }
        if github and u.host == "api.github.com" and u.scheme == "https" and not hop:
            headers["Accept"] = "application/vnd.github+json"
            if cfg.github_token.get_secret_value():
                headers["Authorization"] = (
                    "Bearer " + cfg.github_token.get_secret_value()
                )
        for attempt in range(3):
            throttle(u.host)
            try:
                with (
                    httpx.Client(timeout=10, trust_env=False) as client,
                    client.stream(
                        "GET",
                        u.copy_with(host=ip),
                        headers=headers,
                        extensions={"sni_hostname": u.host},
                    ) as r,
                ):
                    if r.status_code in (301, 302, 303, 307, 308):
                        url = urljoin(url, r.headers["location"])
                        break
                    if r.status_code == 304:
                        return b"", r.headers, url, 304
                    if r.status_code == 429 or r.status_code >= 500:
                        if attempt >= 2:
                            raise FetchError(f"HTTP {r.status_code}")
                        retry = r.headers.get("retry-after", "0")
                        if not retry.isdigit() or int(retry) > 8:
                            raise FetchError(f"HTTP {r.status_code} 请稍后再试")
                        time.sleep(max(2**attempt, int(retry)))
                        continue
                    if r.status_code != 200:
                        raise FetchError(f"HTTP {r.status_code}")
                    if r.headers.get("content-encoding", "identity") != "identity":
                        raise FetchError("不支持的编码")
                    buf = bytearray()
                    start = time.monotonic()
                    for piece in r.iter_raw(32768):
                        if (
                            len(buf) + len(piece) > MAX_BYTES
                            or time.monotonic() - start > 15
                        ):
                            raise FetchError("响应超限")
                        buf.extend(piece)
                    return bytes(buf), r.headers, url, 200
            except httpx.HTTPError as e:
                if attempt >= 2:
                    raise FetchError(type(e).__name__) from None
                time.sleep(2**attempt)
    raise FetchError("重定向次数超限")
