from __future__ import annotations

import pytest

from argus.mt5_connection import (
    REASON_LOGIN_REFUSED,
    REASON_TERMINAL_UNAVAILABLE,
    MT5ConnectionError,
    connect,
)
from tests.conftest import FakeMT5


def test_connect_succeeds_with_valid_client(secrets):
    client = FakeMT5(init_ok=True, login_ok=True)

    result = connect(secrets, client=client)

    assert result is client


def test_connect_fails_when_terminal_unavailable(secrets):
    client = FakeMT5(init_ok=False)
    with pytest.raises(MT5ConnectionError) as info:
        connect(secrets, client=client)

    assert info.value.reason == REASON_TERMINAL_UNAVAILABLE


def test_connect_fails_when_login_refused(secrets):
    client = FakeMT5(init_ok=True, login_ok=False)
    with pytest.raises(MT5ConnectionError) as info:
        connect(secrets, client=client)

    assert info.value.reason == REASON_LOGIN_REFUSED
    assert client.shutdown_called is True
