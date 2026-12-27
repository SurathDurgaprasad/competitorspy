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
