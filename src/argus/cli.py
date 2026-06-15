"""Linha de comando do Argus.

O comando `argus check` e o smoke test da fundacao: carrega a config, conecta no
terminal MT5 e loga — sem enviar nenhuma ordem. Falha rapido com codigo != 0 se a
config estiver incompleta ou o MT5 nao conectar (decisao D-016).
"""

from __future__ import annotations

import argparse

from argus.config import ConfigError, load_config
from argus.logging_setup import setup_logging
from argus.mt5_connection import MT5ConnectionError, connect

# Codigos de saida do processo.
EXIT_OK = 0
EXIT_CONFIG_ERROR = 1
EXIT_MT5_ERROR = 2


def run_check(client=None) -> int:
    """Executa o smoke test: config -> conexao MT5 -> log. Devolve o exit code."""
    logger = setup_logging()

    try:
        config = load_config()
    except ConfigError as error:
        logger.error("invalid configuration", extra={"reason": str(error)})
        return EXIT_CONFIG_ERROR

    logger.info("configuration loaded", extra={"symbol": config.market.symbol, "server": config.secrets.mt5_server})

    try:
        mt5 = connect(config.secrets, client=client)
    except MT5ConnectionError as error:
        logger.error("MT5 connection failed", extra={"reason": error.reason, "detail": str(error)})
        return EXIT_MT5_ERROR

    try:
        logger.info("check passed: MT5 connected, no order sent")
    finally:
        mt5.shutdown()

    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada do comando argus."""
    parser = argparse.ArgumentParser(prog="argus", description="Argus trading bot.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("check", help="Smoke test: connects to MT5 and loads config without trading.")

    args = parser.parse_args(argv)

    if args.command == "check":
        return run_check()

    parser.error(f"unknown command: {args.command}")
    return EXIT_CONFIG_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
