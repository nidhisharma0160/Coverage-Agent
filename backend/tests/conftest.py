"""Shared test fixtures.

block_network fails any test that opens an outbound network connection, so the
default test suite (docs/IMPLEMENTATION_PLAN.md / CLAUDE.md testing
requirements) can never silently depend on a live network call. It only
blocks actual connect attempts (AF_INET/AF_INET6), not local socket plumbing
(e.g. asyncio's self-pipe, which uses AF_UNIX) that in-process tools like
FastAPI's TestClient rely on internally. Tests that intentionally need the
network must be marked @pytest.mark.live and are excluded by default (see
pyproject.toml addopts).
"""

from __future__ import annotations

import socket
from collections.abc import Iterator

import pytest


@pytest.fixture(autouse=True)
def block_network(request: pytest.FixtureRequest) -> Iterator[None]:
    if request.node.get_closest_marker("live"):
        yield
        return

    def guard(self: socket.socket, *args: object, **kwargs: object) -> None:
        if self.family in (socket.AF_INET, socket.AF_INET6):
            raise RuntimeError(
                "Network access attempted in a non-live test. "
                "Mark the test @pytest.mark.live if this is intentional."
            )

    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex
    socket.socket.connect = guard  # type: ignore[assignment]
    socket.socket.connect_ex = guard  # type: ignore[assignment]
    try:
        yield
    finally:
        socket.socket.connect = original_connect  # type: ignore[method-assign]
        socket.socket.connect_ex = original_connect_ex  # type: ignore[method-assign]
