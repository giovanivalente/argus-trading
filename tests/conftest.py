from __future__ import annotations

import logging

import pytest

from argus.config import Secrets


@pytest.fixture(autouse=True)
def reset_argus_logger():
    """Limpa os handlers do logger 'argus' antes e depois de cada teste."""

    def _clear():
        logger = logging.getLogger("argus")
        for handler in list(logger.handlers):
            handler.close()
            logger.removeHandler(handler)
        logger._argus_configured = False

    _clear()
    yield
    _clear()


VALID_CONFIG_TOML = """\
[market]
symbol = "EURUSD"
bias_timeframe = "H1"
zone_timeframe = "M15"
sniper_timeframe = "M1"

[risk]
percent_per_trade = 1.0
min_rr = 2.0

[funnel]
approval_ttl_min = 60
veto_window_min = 30
"""


class FakeMT5:
    """Cliente MT5 falso para testar a conexao sem terminal real."""

    def __init__(self, init_ok: bool = True, login_ok: bool = True):
        self._init_ok = init_ok
        self._login_ok = login_ok
        self.shutdown_called = False

    def initialize(self, login: int = 0, password: str = "", server: str = "") -> bool:
        return self._init_ok

    def login(self, login: int, password: str, server: str) -> bool:
        return self._login_ok

    def last_error(self):
        return (-1, "fake error")

    def shutdown(self) -> None:
        self.shutdown_called = True


@pytest.fixture
def secrets() -> Secrets:
    """Segredos validos para os testes."""
    return Secrets(
        claude_api_key="sk-test",
        mt5_login=12345,
        mt5_password="senha",
        mt5_server="Broker-Demo",
    )


@pytest.fixture
def valid_config_dir(tmp_path, monkeypatch):
    """Monta um diretorio com config.toml valido + env vars e entra nele.

    Devolve o tmp_path ja como diretorio de trabalho, pronto para load_config().
    """
    (tmp_path / "config.toml").write_text(VALID_CONFIG_TOML, encoding="utf-8")
    monkeypatch.setenv("CLAUDE_API_KEY", "sk-test")
    monkeypatch.setenv("MT5_LOGIN", "12345")
    monkeypatch.setenv("MT5_PASSWORD", "senha")
    monkeypatch.setenv("MT5_SERVER", "Broker-Demo")
    monkeypatch.chdir(tmp_path)
    return tmp_path
