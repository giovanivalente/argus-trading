from __future__ import annotations

import logging
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from argus.logging_setup import LOGGER_NAME

if TYPE_CHECKING:
    from pandas import DataFrame

logger = logging.getLogger(LOGGER_NAME)

# Duracao de cada candle, em minutos.
_TF_DURATION_MIN: dict[str, int] = {"H1": 60, "M15": 15, "M5": 5, "M1": 1}

# Nome do atributo de constante de timeframe no pacote MetaTrader5 (ex.: mt5.TIMEFRAME_H1).
_MT5_TF_ATTR: dict[str, str] = {tf: f"TIMEFRAME_{tf}" for tf in _TF_DURATION_MIN}

# Colunas OHLCV mantidas de cada candle.
_OHLCV_COLUMNS = ["open", "high", "low", "close", "tick_volume"]

REASON_FETCH_FAILED = "fetch_failed"
REASON_EMPTY_HISTORY = "empty_history"
REASON_UNKNOWN_TIMEFRAME = "unknown_timeframe"


class CandleSource(Protocol):
    """Fonte de candles injetavel."""

    def copy_rates_from_pos(self, symbol: str, timeframe: int, start_pos: int, count: int): ...


class VisionError(Exception):
    """Falha ao extrair candles."""

    def __init__(self, message: str, reason: str):
        super().__init__(message)
        self.reason = reason


def _import_mt5() -> CandleSource:
    """Importa o pacote MetaTrader5 so quando precisamos do terminal real."""
    import MetaTrader5  # noqa

    return MetaTrader5


def _mt5_timeframe(client: CandleSource, timeframe: str) -> int:
    """Traduz a string da config ('H1') para a constante do MT5 (mt5.TIMEFRAME_H1)."""
    return getattr(client, _MT5_TF_ATTR[timeframe])


def _cache_path(data_dir: str | Path, symbol: str, timeframe: str) -> Path:
    """Caminho do parquet de um simbolo+timeframe (ex.: data/EURUSD_M1.parquet)."""
    return Path(data_dir) / f"{symbol}_{timeframe}.parquet"


def _rates_to_df(rates) -> DataFrame:
    """Converte o array de candles do MT5 num DataFrame OHLCV com `time` em datetime UTC."""
    import pandas as pd

    df_candle = pd.DataFrame(rates)
    # O MT5 entrega o tempo em epoch (segundos); normalizamos para datetime UTC.
    df_candle["time"] = pd.to_datetime(df_candle["time"], unit="s", utc=True)
    return df_candle[["time", *_OHLCV_COLUMNS]].reset_index(drop=True)


def _write_cache_atomic(path: Path, df: DataFrame) -> None:
    """
    Grava o parquet de forma atomica: escreve num .tmp e renomeia so no fim.
    Assim uma falha no meio da escrita nunca deixa um cache pela metade.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    df.to_parquet(tmp_path, index=False)
    os.replace(tmp_path, path)


def _load_valid_cache(path: Path, count: int, timeframe: str, now: datetime) -> DataFrame | None:
    """Le o cache se ele existir, se tiver candles suficientes e estiver atualizado"""
    if not path.is_file():
        return None

    import pandas as pd

    try:
        df = pd.read_parquet(path)
    except Exception:
        logger.warning("cache unreadable; will re-download", extra={"path": str(path)})
        return None

    if len(df) < count:
        return None

    last_time = df["time"].max()
    if now - last_time.to_pydatetime() > pd.Timedelta(minutes=_TF_DURATION_MIN[timeframe]):
        return None

    return df


def _download(client: CandleSource, symbol: str, timeframe: str, count: int) -> DataFrame:
    """Baixa `count` candles do MT5 para um timeframe. Erra com causa nomeada."""
    tf_const = _mt5_timeframe(client, timeframe)
    try:
        rates = client.copy_rates_from_pos(symbol, tf_const, 0, count)
    except Exception as exc:
        raise VisionError(
            f"failed to fetch candles for {symbol} {timeframe}: {exc}", reason=REASON_FETCH_FAILED
        ) from exc

    if rates is None or len(rates) == 0:
        raise VisionError(f"empty history for {symbol} {timeframe}", reason=REASON_EMPTY_HISTORY)

    return _rates_to_df(rates)


def fetch_candles(
    symbol: str,
    timeframes: list[str],
    count: int,
    *,
    client: CandleSource | None = None,
    data_dir: str | Path = "data",
    now: datetime | None = None,
) -> dict[str, DataFrame]:
    """Devolve os candles de cada timeframe."""
    if now is None:
        now = datetime.now(UTC)

    for timeframe in timeframes:
        if timeframe not in _TF_DURATION_MIN:
            raise VisionError(f"unknown timeframe: {timeframe}", reason=REASON_UNKNOWN_TIMEFRAME)

    result: dict[str, DataFrame] = {}
    for timeframe in timeframes:
        path = _cache_path(data_dir, symbol, timeframe)
        cached = _load_valid_cache(path, count, timeframe, now)
        if cached is not None:
            logger.info("cache hit", extra={"symbol": symbol, "timeframe": timeframe, "candles": len(cached)})
            result[timeframe] = cached
            continue

        if client is None:
            client = _import_mt5()
        df = _download(client, symbol, timeframe, count)
        _write_cache_atomic(path, df)
        logger.info(
            "cache miss; downloaded and revalidated",
            extra={"symbol": symbol, "timeframe": timeframe, "candles": len(df)},
        )
        result[timeframe] = df

    return result


def align_multitimeframe(candles_by_timeframe: dict[str, DataFrame]) -> DataFrame:
    """
    Alinha os timeframes sem look-ahead: cada candle base recebe so o contexto
    dos timeframes superiores ja fechados no seu inicio.
    """
    import pandas as pd

    timeframes = [tf for tf in candles_by_timeframe if tf in _TF_DURATION_MIN]
    if not timeframes:
        raise VisionError("no known timeframe to align", reason=REASON_UNKNOWN_TIMEFRAME)

    # Menor duracao = timeframe base (ex.: M1). Os demais entram como contexto.
    timeframes.sort(key=lambda tf: _TF_DURATION_MIN[tf])
    base_tf = timeframes[0]
    aligned = candles_by_timeframe[base_tf].sort_values("time").reset_index(drop=True)

    for timeframe in timeframes[1:]:
        higher = candles_by_timeframe[timeframe].sort_values("time").reset_index(drop=True)
        duration = pd.Timedelta(minutes=_TF_DURATION_MIN[timeframe])
        # close_time = quando aquele candle superior fechou.
        higher = higher.assign(close_time=higher["time"] + duration)
        prefix = f"{timeframe.lower()}_"
        renamed = {col: f"{prefix}{col}" for col in _OHLCV_COLUMNS}
        context = higher[["close_time", *_OHLCV_COLUMNS]].rename(columns=renamed)
        aligned = pd.merge_asof(aligned, context, left_on="time", right_on="close_time", direction="backward")
        aligned = aligned.drop(columns="close_time")

    logger.info("aligned multi-timeframe", extra={"timeframes": timeframes, "rows": len(aligned)})
    return aligned
