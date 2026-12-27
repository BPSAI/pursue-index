"""Socket and TLS fakes for tests that check where an outbound fetch connects.

``install`` replaces ``socket.getaddrinfo``, ``socket.create_connection`` and
``ssl.SSLContext.wrap_socket`` for one test: name lookups answer from a script, each
connection records the address it was asked to dial and plays back one canned HTTP
response, and each TLS wrap records the server name and the context's verification
settings. Nothing here opens a real socket or asks a real resolver.
"""

from __future__ import annotations

import io
import socket
import ssl
from dataclasses import dataclass, field

import pytest


class FakeSocket:
    """Enough of a socket for ``http.client`` and ``httpcore``: send, recv, makefile."""

    def __init__(self, response: bytes, address: str = "") -> None:
        self._reader = io.BytesIO(response)
        self.sent = b""
        self.address = address
        self.closed = False

    def sendall(self, data: bytes) -> None:
        self.sent += bytes(data)

    def send(self, data: bytes) -> int:
        self.sent += bytes(data)
        return len(data)

    def recv(self, n: int) -> bytes:
        return self._reader.read(n)

    def makefile(self, mode: str = "rb", *args, **kwargs):
        return self._reader

    def settimeout(self, timeout) -> None:
        return None

    def setsockopt(self, *args) -> None:
        return None

    def close(self) -> None:
        self.closed = True


@dataclass
class Network:
    """What the fakes saw: lookups, dialed addresses, TLS wraps and the bytes sent."""

    answers: list[str]
    responses: list[bytes]
    lookups: list[str] = field(default_factory=list)
    connects: list[tuple[str, int]] = field(default_factory=list)
    tls: list[dict] = field(default_factory=list)
    sockets: list[FakeSocket] = field(default_factory=list)
    refused: set[str] = field(default_factory=set)
    timed_out: set[str] = field(default_factory=set)
    #: Addresses whose connection succeeds but whose TLS handshake raises ``ssl.SSLError``.
    handshake_failed: set[str] = field(default_factory=set)
    #: When set, one lookup answers with all of these addresses, in order.
    multi: list[str] = field(default_factory=list)

    def getaddrinfo(self, host, port=None, *args, **kwargs):
        self.lookups.append(str(host))
        ips = self.multi or [self.answers[min(len(self.lookups), len(self.answers)) - 1]]
        return [
            (
                socket.AF_INET6 if ":" in ip else socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                (ip, port or 0),
            )
            for ip in ips
        ]

    def create_connection(self, address, *args, **kwargs):
        self.connects.append((str(address[0]), int(address[1])))
        if str(address[0]) in self.refused:
            raise ConnectionRefusedError(f"refused {address[0]}")
        if str(address[0]) in self.timed_out:
            raise TimeoutError(f"timed out {address[0]}")
        failing = str(address[0]) in self.handshake_failed
        sock = FakeSocket(b"" if failing else self.responses.pop(0), str(address[0]))
        self.sockets.append(sock)
        return sock

    def sent(self) -> bytes:
        return b"".join(s.sent for s in self.sockets)


def install(
    monkeypatch: pytest.MonkeyPatch,
    answers: list[str],
    responses: list[bytes],
    *,
    multi: list[str] | None = None,
    refuse: tuple[str, ...] = (),
    timeout: tuple[str, ...] = (),
    handshake_fail: tuple[str, ...] = (),
) -> Network:
    """Route lookups, connects and TLS wraps for this test through a ``Network``.

    ``answers`` gives the address of the 1st, 2nd... lookup; the last one repeats. ``multi``
    makes every lookup answer with all of those addresses at once. A connect to an address in
    ``refuse`` is recorded and then raises ``ConnectionRefusedError``; one in ``timeout``
    raises ``TimeoutError``; one in ``handshake_fail`` connects, then its TLS wrap raises
    ``ssl.SSLError``."""
    net = Network(
        list(answers),
        list(responses),
        multi=list(multi or []),
        refused=set(refuse),
        timed_out=set(timeout),
        handshake_failed=set(handshake_fail),
    )

    def wrap_socket(
        ctx,
        sock,
        server_side=False,
        do_handshake_on_connect=True,
        suppress_ragged_eofs=True,
        server_hostname=None,
        session=None,
    ):
        net.tls.append(
            {
                "server_hostname": server_hostname,
                "check_hostname": ctx.check_hostname,
                "verify_mode": ctx.verify_mode,
            }
        )
        if getattr(sock, "address", "") in net.handshake_failed:
            raise ssl.SSLError("handshake failure")
        return sock

    monkeypatch.setattr(socket, "getaddrinfo", net.getaddrinfo)
    monkeypatch.setattr(socket, "create_connection", net.create_connection)
    monkeypatch.setattr(ssl.SSLContext, "wrap_socket", wrap_socket)
    return net


def http_response(
    status: int = 200, body: bytes = b"<urlset/>", headers: dict[str, str] | None = None
) -> bytes:
    """One HTTP/1.1 response that closes its connection."""
    reason = {200: "OK", 301: "Moved Permanently", 302: "Found"}.get(status, "Status")
    lines = [f"HTTP/1.1 {status} {reason}", f"Content-Length: {len(body)}", "Connection: close"]
    lines += [f"{k}: {v}" for k, v in (headers or {}).items()]
    return ("\r\n".join(lines) + "\r\n\r\n").encode("ascii") + body
