import socket
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fixture_server import FixtureSite  # noqa: E402


_REAL_CONNECT = socket.socket.connect


def install_network_guard(mp: pytest.MonkeyPatch) -> None:
    """Fail loudly if anything tries to reach a non-localhost address; drop any real API key."""

    def guarded(self, address):
        host = address[0] if isinstance(address, tuple) else address
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise RuntimeError(f"Real network access attempted in tests: {address!r}")
        return _REAL_CONNECT(self, address)

    mp.setattr(socket.socket, "connect", guarded)
    mp.delenv("ANTHROPIC_API_KEY", raising=False)
    # hosted settings from a developer's shell must never leak into a test run
    for name in ("CS_DATABASE_URL", "CS_SEND_ENABLED", "CS_RESEND_API_KEY", "CS_MAIL_FROM", "CS_SEND_ONLY_TO"):
        mp.delenv(name, raising=False)


class FakeClock:
    """Deterministic monotonic clock: ``sleep`` advances time instantly and is recorded."""

    def __init__(self, start: float = 1000.0):
        self.t = start
        self.slept: list[float] = []

    def monotonic(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.t += seconds


def clocked_fetcher(clock: FakeClock, **kw):
    """A PoliteFetcher on ``clock`` that records (host, clock time) at the start of every request.

    The rate limiter decides when each request may start, so these client-side start times
    are exactly what it controls. Server arrival times depend on the machine and jitter.
    """
    from competitorspy.fetcher import PoliteFetcher

    f = PoliteFetcher(monotonic=clock.monotonic, sleep=clock.sleep, **kw)
    f.starts = []
    real_wait = f.rate.wait

    def wait(host, extra_delay=0.0):
        real_wait(host, extra_delay)
        f.starts.append((host, clock.t))

    f.rate.wait = wait
    return f


def gaps_per_host(starts) -> dict:
    by_host: dict = {}
    for host, t in starts:
        by_host.setdefault(host, []).append(t)
    return {h: [b - a for a, b in zip(ts, ts[1:])] for h, ts in by_host.items()}


@pytest.fixture(autouse=True)
def _no_real_network(monkeypatch):
    install_network_guard(monkeypatch)


def start_sites() -> dict:
    return {
        "bramblecloud": FixtureSite("bramblecloud").start(),
        "quillstack": FixtureSite("quillstack").start(),
        # Ferntide sends only Last-Modified (no ETag) to exercise If-Modified-Since.
        "ferntide": FixtureSite("ferntide", use_etag=False).start(),
    }


@pytest.fixture
def sites():
    started = start_sites()
    yield started
    for s in started.values():
        s.stop()


@pytest.fixture
def bramble():
    s = FixtureSite("bramblecloud").start()
    yield s
    s.stop()
