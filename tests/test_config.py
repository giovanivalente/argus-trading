from __future__ import annotations

from pathlib import Path

import pytest

from argus.config import ConfigError, load_config

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_loads_strategy_params_separate_from_secrets(valid_config_dir):
    config = load_config()

    assert config.market.symbol == "EURUSD"
    assert config.risk.percent_per_trade == 1.0
    assert config.funnel.approval_ttl_min == 60
    assert config.secrets.mt5_login == 12345
    assert config.secrets.claude_api_key == "sk-test"


def test_gitignore_covers_env_file():
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()

    assert ".env" in [line.strip() for line in gitignore]


def test_missing_config_toml_raises_named_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ConfigError, match="config.toml not found"):
        load_config()


def test_missing_strategy_field_names_the_field(tmp_path, monkeypatch):
    (tmp_path / "config.toml").write_text('[market]\nsymbol = "EURUSD"\n', encoding="utf-8")
    monkeypatch.setenv("CLAUDE_API_KEY", "sk")
    monkeypatch.setenv("MT5_LOGIN", "1")
    monkeypatch.setenv("MT5_PASSWORD", "p")
    monkeypatch.setenv("MT5_SERVER", "s")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ConfigError, match="bias_timeframe"):
        load_config()


def test_missing_secret_names_the_secret(valid_config_dir, monkeypatch):
    monkeypatch.delenv("MT5_PASSWORD", raising=False)
    with pytest.raises(ConfigError, match="MT5_PASSWORD"):
        load_config()


def test_non_numeric_login_is_rejected(valid_config_dir, monkeypatch):
    monkeypatch.setenv("MT5_LOGIN", "abc")
    with pytest.raises(ConfigError, match="MT5_LOGIN must be numeric"):
        load_config()
