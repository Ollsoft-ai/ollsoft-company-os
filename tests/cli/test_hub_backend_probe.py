"""A busy backend is not a dead one.

A page that pulls dozens of images through the backend at once fills its
accept queue, and connect() then fails with EAGAIN. The hub took that for a
dead backend, unlinked its socket and started a second one — every terminal
the first backend ran (agents mid-task among them) kept running where no
request could ever reach it again.
"""
import os
import socket
import tempfile
from pathlib import Path

from kb_platform import hub
from kb_platform.hub import _probe_backend


def _stalled_listener(path: Path, backlog: int = 1) -> socket.socket:
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(path))
    srv.listen(backlog)          # never accept(): a backend whose queue is full
    return srv


def test_a_full_accept_queue_reads_as_busy_and_a_closed_socket_as_down():
    with tempfile.TemporaryDirectory() as d:
        sock = Path(d) / "backend.sock"
        assert _probe_backend(sock) == "down"            # nothing there
        srv = _stalled_listener(sock)
        held = []
        try:
            states = []
            for _ in range(6):
                c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                c.setblocking(False)
                try:
                    c.connect(str(sock))
                    held.append(c)
                except BlockingIOError:
                    c.close()
                    break
            states.append(_probe_backend(sock))
            assert states == ["busy"], states
        finally:
            for c in held:
                c.close()
            srv.close()
        assert _probe_backend(sock) == "down"            # left behind by a dead process


def test_only_a_backend_saturated_past_the_grace_is_replaced(monkeypatch):
    h = hub.Hub.__new__(hub.Hub)                         # no session key, no services
    h._busy_since = {}
    uid = os.geteuid()
    with tempfile.TemporaryDirectory() as d:
        sock = Path(d) / "backend.sock"
        sock.touch()
        clock = [1000.0]
        monkeypatch.setattr(hub.time, "monotonic", lambda: clock[0])
        monkeypatch.setattr(hub, "_probe_backend", lambda s: state[0])
        state = ["busy"]
        assert h._backend_alive(sock, uid) is True
        clock[0] += hub.BACKEND_BUSY_GRACE - 1
        assert h._backend_alive(sock, uid) is True
        clock[0] += 2
        assert h._backend_alive(sock, uid) is False, "wedged that long: replace it"
        state = ["up"]
        assert h._backend_alive(sock, uid) is True
        state = ["busy"]
        assert h._backend_alive(sock, uid) is True, "a fresh burst starts a fresh grace"
        state = ["down"]
        assert h._backend_alive(sock, uid) is False
