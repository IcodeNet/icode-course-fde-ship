"""Every repository test runs offline: a connection to anything but this computer fails the test that makes it.

The guard covers the tests in this folder. The lessons' own tests run each step in a child process (the planted bugs)
and through the workshop, where they need no network either: they read text, given files and recorded replies, and
never reach a cloud, a registry or a model provider.
"""

import ipaddress
import socket

import pytest

_connect = socket.socket.connect
_connect_ex = socket.socket.connect_ex
_getaddrinfo = socket.getaddrinfo


def _local(address: object) -> bool:
    if not isinstance(address, tuple):
        return True  # a Unix socket, a file on this computer
    host = str(address[0])
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _guarded_connect(self: socket.socket, address: object) -> None:
    if not _local(address):
        raise RuntimeError(f"a repository test tried to reach {address!r}; every test must run offline")
    _connect(self, address)  # type: ignore[arg-type]


def _guarded_connect_ex(self: socket.socket, address: object) -> int:
    if not _local(address):
        raise RuntimeError(f"a repository test tried to reach {address!r}; every test must run offline")
    return _connect_ex(self, address)  # type: ignore[arg-type]


def _guarded_getaddrinfo(host: object, *args: object, **kwargs: object) -> object:
    if host is not None and not _local((host, 0)):
        raise RuntimeError(f"a repository test tried to look up {host!r}; every test must run offline")
    return _getaddrinfo(host, *args, **kwargs)  # type: ignore[arg-type]


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socket.socket, "connect", _guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", _guarded_connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", _guarded_getaddrinfo)
