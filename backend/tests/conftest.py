"""Shared conftest — provides a session-scoped event loop for async tests
using Motor so tests don't create per-call loops (which would leave Motor's
client bound to a closed loop and break subsequent async tests in the same
xdist worker).
"""
import asyncio
import pytest


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    yield loop
    loop.close()


@pytest.fixture(scope="session", autouse=True)
def _ensure_session_loop():
    """Ensure a session-scoped loop is installed before any test runs so
    Motor binds to it (and stays alive for the whole session)."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    yield loop
