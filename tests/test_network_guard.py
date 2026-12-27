import socket

import pytest


def test_guard_blocks_real_network():
    with pytest.raises(RuntimeError, match="Real network access"):
        socket.create_connection(("192.0.2.1", 80), timeout=0.5)  # TEST-NET-1, never routable
