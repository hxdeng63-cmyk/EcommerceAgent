"""Request-local HTTP transport. No hooks on shared SDKs or global sockets."""

from __future__ import annotations

import socket
import ssl
from typing import Any

import httpcore
import httpx
from httpcore._backends.sync import SyncStream

from services.answer_v2.execution import call_if_active


class _Stream(SyncStream):
    def write(self, buffer: bytes, timeout: float | None = None) -> None:
        # Headers and body are separate writes. A successful connect (or even
        # a partial send) does not authorize the next socket operation.
        sock = self._sock
        sock.settimeout(timeout)
        send = sock._sslobj.write if isinstance(sock, ssl.SSLSocket) else sock.send
        try:
            while buffer:
                sent = call_if_active(send, buffer)
                if not sent:
                    raise httpcore.WriteError("socket closed")
                buffer = buffer[sent:]
        except TimeoutError as exc:
            raise httpcore.WriteTimeout from exc
        except OSError as exc:
            raise httpcore.WriteError from exc

    def start_tls(
        self, ssl_context: ssl.SSLContext, server_hostname: str | None = None, timeout: float | None = None
    ) -> _Stream:
        # Keep httpx's certificate and hostname verification. Separate socket
        # wrapping from the native handshake so that it too is revocable.
        sock = self._sock
        try:
            sock.settimeout(timeout)
            sock = ssl_context.wrap_socket(sock, server_hostname=server_hostname, do_handshake_on_connect=False)
            call_if_active(sock._sslobj.do_handshake)
            return _Stream(sock)
        except BaseException:
            sock.close()
            raise


class _Backend(httpcore.SyncBackend):
    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Any = None,
    ) -> _Stream:
        # DNS and each address attempt are independent cancellation points.
        addresses = call_if_active(socket.getaddrinfo, host, port, 0, socket.SOCK_STREAM)
        last: OSError | None = None
        for family, kind, protocol, _, address in addresses:
            try:
                sock = socket.socket(family, kind, protocol)
                try:
                    sock.settimeout(timeout)
                    if local_address:
                        sock.bind((local_address, 0))
                    for option in socket_options or ():
                        sock.setsockopt(*option)
                    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    call_if_active(sock.connect, address)
                    return _Stream(sock)
                except BaseException:
                    sock.close()
                    raise
            except OSError as exc:
                last = exc
        if isinstance(last, TimeoutError):
            raise httpcore.ConnectTimeout from last
        raise httpcore.ConnectError from last


class RequestTransport(httpx.HTTPTransport):
    def __init__(self) -> None:
        self._pool = httpcore.ConnectionPool(
            ssl_context=httpx.create_ssl_context(trust_env=False),
            network_backend=_Backend(),
            retries=0,
        )
