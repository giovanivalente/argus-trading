from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


class ConfigError(Exception):
    """Erro de configuracao: arquivo ausente ou campo obrigatorio faltando."""


@dataclass(frozen=True)
class Market:
    symbol: str
    bias_timeframe: str
    zone_timeframe: str
    sniper_timeframe: str


@dataclass(frozen=True)
class Risk:
    percent_per_trade: float
    min_rr: float


@dataclass(frozen=True)
class Funnel:
    approval_ttl_min: int
    veto_window_min: int


@dataclass(frozen=True)
class Secrets:
    mt5_login: int
    mt5_password: str
    mt5_server: str
    claude_api_key: str = ""


@dataclass(frozen=True)
class Config:
    market: Market
    risk: Risk
    funnel: Funnel
    secrets: Secrets


def _require(table: dict, section: str, key: str):
    if section not in table:
        raise ConfigError(f"section [{section}] missing from config.toml")
    if key not in table[section]:
        raise ConfigError(f"field '{key}' missing from section [{section}] in config.toml")
    return table[section][key]


def _require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"secret '{name}' missing")
    return value


def load_config(toml_path: str | Path = "config.toml", env_path: str | Path = ".env") -> Config:
    """Le config.toml + .env e devolve um Config validado."""
    toml_path = Path(toml_path)
    if not toml_path.is_file():
        raise ConfigError(f"config.toml not found at {toml_path}")

    with toml_path.open("rb") as file:
        data = tomllib.load(file)

    market = Market(
        symbol=_require(data, "market", "symbol"),
        bias_timeframe=_require(data, "market", "bias_timeframe"),
        zone_timeframe=_require(data, "market", "zone_timeframe"),
        sniper_timeframe=_require(data, "market", "sniper_timeframe"),
    )
    risk = Risk(
        percent_per_trade=float(_require(data, "risk", "percent_per_trade")),
        min_rr=float(_require(data, "risk", "min_rr")),
    )
    funnel = Funnel(
        approval_ttl_min=int(_require(data, "funnel", "approval_ttl_min")),
        veto_window_min=int(_require(data, "funnel", "veto_window_min")),
    )

    load_dotenv(env_path)
    raw_login = _require_env("MT5_LOGIN")
    if not raw_login.isdigit():
        raise ConfigError(f"MT5_LOGIN must be numeric, got: {raw_login!r}")
    
    secrets = Secrets(
        mt5_login=int(raw_login),
        mt5_password=_require_env("MT5_PASSWORD"),
        mt5_server=_require_env("MT5_SERVER"),
        claude_api_key=os.environ.get("CLAUDE_API_KEY", "").strip(),
    )

    return Config(market=market, risk=risk, funnel=funnel, secrets=secrets)
