from __future__ import annotations

from typing import Protocol, cast

REASON_TERMINAL_UNAVAILABLE = "terminal_unavailable"
REASON_LOGIN_REFUSED = "login_refused"


class MT5Client(Protocol):
    def initialize(self, login: int = ..., password: str = ..., server: str = ...) -> bool: ...
    def login(self, login: int, password: str, server: str) -> bool: ...
    def last_error(self): ...
    def shutdown(self) -> None: ...


class MT5ConnectionError(Exception):
    """Falha ao conectar/logar no terminal MT5, com a causa em `reason`."""

    def __init__(self, message: str, reason: str):
        super().__init__(message)
        self.reason = reason


def _import_mt5() -> MT5Client:
    """Importa o pacote MetaTrader5 so quando precisamos do terminal real."""
    import MetaTrader5  # noqa

    return cast(MT5Client, MetaTrader5)


def connect(secrets, client: MT5Client | None = None) -> MT5Client:
    """Inicializa o terminal e faz login. Devolve o cliente conectado."""
    if client is None:
        client = _import_mt5()

    initialized = client.initialize(login=secrets.mt5_login, password=secrets.mt5_password, server=secrets.mt5_server)
    if not initialized:
        raise MT5ConnectionError(
            f"failed to initialize MT5 terminal: {client.last_error()}", reason=REASON_TERMINAL_UNAVAILABLE
        )

    # Confirma o login na conta
    logged_in = client.login(secrets.mt5_login, password=secrets.mt5_password, server=secrets.mt5_server)
    if not logged_in:
        error = client.last_error()
        client.shutdown()
        raise MT5ConnectionError(
            f"MT5 login refused (login={secrets.mt5_login}, server={secrets.mt5_server}): {error}",
            reason=REASON_LOGIN_REFUSED,
        )

    return client
