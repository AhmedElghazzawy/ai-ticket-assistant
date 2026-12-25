"""Protection for public endpoints: clean text, per-visitor rate limits, the visitor's address, CSRF."""

import threading
import time
from collections import defaultdict, deque
from ipaddress import IPv4Address, IPv6Network, ip_address
from typing import Annotated
from urllib.parse import urlparse

from fastapi import HTTPException, Request
from pydantic import AfterValidator


def clean_text(text: str) -> str:
    """Trimmed; blank text and NUL characters (Postgres cannot store them) are refused here,
    before any Gemini call is paid for (found by stress tests)."""
    text = text.strip()
    if not text:
        raise ValueError("the message is blank")
    if "\x00" in text:
        raise ValueError("the message contains a NUL character")
    return text


# Text a person typed, cleaned the same way wherever it arrives.
CleanText = Annotated[str, AfterValidator(clean_text)]


class RateLimiter:
    """Per-visitor limits, counted in memory only: an IP address is personal data, so it is never
    written to disk or logs. Resets on restart and works for one server: fine for our single
    machine (several servers would need a shared counter, e.g. Redis)."""

    def __init__(self, limits: tuple[tuple[int, float], ...] = ((5, 60.0), (30, 86_400.0))):
        self.limits = limits  # (how many, within how many seconds)
        self.seen: defaultdict[str, deque[float]] = defaultdict(deque)
        self.lock = threading.Lock()  # requests run on several threads at once

    def allow(self, visitor: str) -> bool:
        return self.admit(visitor) is not None

    def admit(self, visitor: str) -> float | None:
        """Like allow, but returns when the visitor was counted, so exactly this count can be given
        back later. None: over a limit."""
        now = time.monotonic()
        longest = max(window for _, window in self.limits)
        with self.lock:
            times = self.seen[visitor]
            while times and now - times[0] > longest:  # forget what is too old to matter
                times.popleft()
            if any(sum(now - t < window for t in times) >= most for most, window in self.limits):
                return None
            times.append(now)
            return now

    def give_back(self, visitor: str, counted_at: float) -> None:
        """Take back one count: the visitor got nothing for it."""
        with self.lock:
            if counted_at in self.seen[visitor]:  # it may be forgotten already
                self.seen[visitor].remove(counted_at)


def client_ip(request: Request, header: str) -> str:
    """The visitor's address, for rate limits only (never stored or logged).

    Behind a hosting proxy every request seems to come from the proxy. `header` (CLIENT_IP_HEADER)
    names the header in which the proxy puts the real visitor (Render: "cf-connecting-ip"). Empty:
    the header is ignored, because a visitor could fake it. NOT X-Forwarded-For with "trust all":
    its left-most address is written by the visitor, so a bot could invent a new address every time.
    """
    if header and (forwarded := request.headers.get(header)):
        return one_visitor(forwarded.strip())
    return one_visitor(request.client.host) if request.client else "unknown"


def one_visitor(address: str) -> str:
    """An IPv6 connection owns a whole /64 network, so its visitor could use a new address for every
    request: the network counts, not the address."""
    try:
        ip = ip_address(address)
    except ValueError:  # not an address, e.g. the test client's name
        return address
    if isinstance(ip, IPv4Address):
        return str(ip)
    if ip.ipv4_mapped:  # an IPv4 address written as IPv6: all of them share one /64
        return str(ip.ipv4_mapped)
    return str(IPv6Network((int(ip), 64), strict=False))


def same_origin(request: Request) -> None:
    """CSRF guard: a change (POST, PATCH, ...) coming from another website is refused. Browsers
    send an Origin header with such requests; tools like curl send none and are not affected."""
    origin = request.headers.get("origin")
    unsafe = request.method not in ("GET", "HEAD")
    if unsafe and origin and urlparse(origin).netloc != request.headers.get("host"):
        raise HTTPException(status_code=403, detail="Request from another website refused.")
