from __future__ import annotations

from argus.cli import EXIT_CONFIG_ERROR, EXIT_MT5_ERROR, EXIT_OK, run_check
from tests.conftest import FakeMT5


def test_check_succeeds_and_sends_no_order(valid_config_dir):
    client = FakeMT5(init_ok=True, login_ok=True)

    code = run_check(client=client)

    assert code == EXIT_OK
    assert client.shutdown_called is True


def test_check_fails_with_config_error_exit_code(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # sem config.toml
    client = FakeMT5()

    code = run_check(client=client)

    assert code == EXIT_CONFIG_ERROR
    assert code != EXIT_OK


def test_check_fails_with_mt5_error_exit_code(valid_config_dir):
    client = FakeMT5(init_ok=False)

    code = run_check(client=client)
    
    assert code == EXIT_MT5_ERROR
    assert code != EXIT_OK
