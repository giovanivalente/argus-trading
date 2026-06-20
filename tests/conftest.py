from __future__ import annotations

import logging

import pytest
from pandas import DataFrame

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


def make_candles(start: str, periods: int, freq_min: int, base_price: float = 1.10) -> DataFrame:
    """Monta uma serie sintetica de candles com timestamps controlados."""
    import pandas as pd

    times = pd.date_range(start=start, periods=periods, freq=f"{freq_min}min", tz="UTC")
    opens = [base_price + i * 0.0001 for i in range(periods)]
    return pd.DataFrame(
        {
            "time": times,
            "open": opens,
            "high": [o + 0.0002 for o in opens],
            "low": [o - 0.0002 for o in opens],
            "close": [o + 0.0001 for o in opens],
            "tick_volume": [100 + i for i in range(periods)],
        }
    )


def _df_to_rates(frame):
    """Converte um DataFrame de candles no array estruturado que o MT5 devolve."""
    import numpy as np

    epoch = frame["time"].map(lambda t: int(t.timestamp()))
    rates = np.empty(
        len(frame),
        dtype=[
            ("time", "i8"),
            ("open", "f8"),
            ("high", "f8"),
            ("low", "f8"),
            ("close", "f8"),
            ("tick_volume", "i8"),
        ],
    )
    rates["time"] = epoch.to_numpy()
    for col in ("open", "high", "low", "close", "tick_volume"):
        rates[col] = frame[col].to_numpy()
    return rates


class FakeCandleSource:
    TIMEFRAME_H1 = 16385
    TIMEFRAME_M15 = 15
    TIMEFRAME_M5 = 5
    TIMEFRAME_M1 = 1

    _NAME_TO_CONST = {
        "H1": TIMEFRAME_H1,
        "M15": TIMEFRAME_M15,
        "M5": TIMEFRAME_M5,
        "M1": TIMEFRAME_M1,
    }

    def __init__(self, series_by_timeframe: dict, *, fail: bool = False):
        self.calls = 0
        self.fail = fail
        self._rates_by_const = {}
        for timeframe, frame in series_by_timeframe.items():
            self._rates_by_const[self._NAME_TO_CONST[timeframe]] = _df_to_rates(frame)

    def copy_rates_from_pos(self, symbol: str, timeframe: int, start_pos: int, count: int):
        self.calls += 1
        if self.fail:
            raise RuntimeError("connection lost")
        rates = self._rates_by_const.get(timeframe)
        if rates is None:
            return None
        # pos 0 = mais recente; devolve os `count` ultimos, em ordem crescente.
        return rates[-count:] if count else rates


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
