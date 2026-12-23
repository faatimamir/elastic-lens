import errno
import socket

import pytest

from elastic_lens.cli import _bind_available_socket


def test_uses_requested_port_when_available():
    sock, port = _bind_available_socket("127.0.0.1", 0)
    try:
        assert port > 0
        assert sock.getsockname()[1] == port
    finally:
        sock.close()


def test_uses_next_port_when_requested_port_is_occupied():
    occupied = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    occupied.bind(("127.0.0.1", 0))
    occupied.listen(1)
    busy_port = occupied.getsockname()[1]

    try:
        sock, selected_port = _bind_available_socket("127.0.0.1", busy_port, attempts=2)
        try:
            assert selected_port == busy_port + 1
        finally:
            sock.close()
    finally:
        occupied.close()


def test_raises_when_no_port_is_available(monkeypatch):
    class BusySocket:
        def __init__(self, *args):
            pass

        def bind(self, address):
            raise OSError(errno.EADDRINUSE, "Address already in use")

        def close(self):
            pass

    monkeypatch.setattr(socket, "socket", BusySocket)
    with pytest.raises(SystemExit, match="No available port found"):
        _bind_available_socket("127.0.0.1", 8000, attempts=2)
