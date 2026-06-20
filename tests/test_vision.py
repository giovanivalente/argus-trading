from __future__ import annotations

import logging
from datetime import UTC, datetime

import pandas as pd
import pytest

from argus.vision import (
    REASON_EMPTY_HISTORY,
    REASON_FETCH_FAILED,
    REASON_UNKNOWN_TIMEFRAME,
    VisionError,
    align_multitimeframe,
    fetch_candles,
)
from tests.conftest import FakeCandleSource, make_candles

# Corte de atualidade do cache fixado no ultimo candle das series sinteticas (11:09),
# para o teste nao depender do relogio real nem disparar revalidacao por idade.
NOW = datetime(2024, 1, 1, 11, 9, tzinfo=UTC)


def test_each_m15_receives_the_last_closed_h1():
    h1 = make_candles("2024-01-01 08:00", periods=3, freq_min=60)  # 08:00, 09:00, 10:00
    m15 = make_candles("2024-01-01 09:00", periods=5, freq_min=15)  # 09:00..10:00

    # Quando o sistema alinha os timeframes
    aligned = align_multitimeframe({"H1": h1, "M15": m15})

    # Entao cada M15 recebe so o H1 cujo fechamento e anterior ao seu inicio.
    # M15 09:15 -> H1 08:00 (fecha 09:00, ja fechado); H1 09:00 fecha 10:00, ainda em formacao.
    row_0915 = aligned.loc[aligned["time"] == pd.Timestamp("2024-01-01 09:15", tz="UTC")].iloc[0]
    assert row_0915["h1_open"] == h1.iloc[0]["open"]  # H1 08:00

    # M15 10:00 -> H1 09:00 ja fechou (fecha exatamente 10:00).
    row_1000 = aligned.loc[aligned["time"] == pd.Timestamp("2024-01-01 10:00", tz="UTC")].iloc[0]
    assert row_1000["h1_open"] == h1.iloc[1]["open"]  # H1 09:00


def test_forming_higher_candle_does_not_leak_to_lower():
    # Dado um candle H1 ainda em formacao e M15 que comecam dentro dele
    h1 = make_candles("2024-01-01 09:00", periods=1, freq_min=60)  # so o H1 09:00 (fecha 10:00)
    m15 = make_candles("2024-01-01 09:00", periods=4, freq_min=15)  # 09:00, 09:15, 09:30, 09:45

    # Quando o sistema alinha os timeframes
    aligned = align_multitimeframe({"H1": h1, "M15": m15})

    # Entao nenhum M15 dentro do H1 em formacao enxerga esse H1 (contexto vazio).
    assert aligned["h1_open"].isna().all()


def test_chained_alignment_of_four_timeframes_has_no_look_ahead():
    h1 = make_candles("2024-01-01 08:00", periods=4, freq_min=60)
    m15 = make_candles("2024-01-01 08:00", periods=16, freq_min=15)
    m5 = make_candles("2024-01-01 08:00", periods=48, freq_min=5)
    m1 = make_candles("2024-01-01 08:00", periods=240, freq_min=1)

    aligned = align_multitimeframe({"H1": h1, "M15": m15, "M5": m5, "M1": m1})

    # Entao cada linha base e um M1 e nenhum contexto vaza um candle ainda em formacao.
    assert len(aligned) == len(m1)
    durations = {"m5": 5, "m15": 15, "h1": 60}
    for prefix, minutes in durations.items():
        ctx = aligned[["time", f"{prefix}_open"]].dropna()
        # O candle de contexto fecha em (open_do_contexto + duracao); deve ser <= inicio do M1.
        ctx_open_time = ctx[f"{prefix}_open"].map(lambda o, p=prefix: _open_time_for(o, h1, m15, m5, p))
        close_time = ctx_open_time + pd.Timedelta(minutes=minutes)
        assert (close_time <= ctx["time"]).all()


def _open_time_for(open_value, h1, m15, m5, prefix):
    """Acha o `time` do candle de contexto a partir do seu open (series tem opens unicos)."""
    source = {"h1": h1, "m15": m15, "m5": m5}[prefix]
    return source.loc[source["open"] == open_value, "time"].iloc[0]


def test_alignment_does_not_break_or_invent_on_gaps():
    # Dado uma serie M15 com um buraco (feriado): pulo de 09:15 direto para 10:00
    h1 = make_candles("2024-01-01 08:00", periods=3, freq_min=60)
    m15_full = make_candles("2024-01-01 09:00", periods=5, freq_min=15)
    m15_gap = m15_full.drop(index=[2, 3]).reset_index(drop=True)  # remove 09:30 e 09:45

    # Quando alinha
    aligned = align_multitimeframe({"H1": h1, "M15": m15_gap})

    # Entao nao inventa candle (mesma contagem de linhas que a serie com buraco) e nao quebra.
    assert len(aligned) == len(m15_gap)
    assert not (aligned["time"] == pd.Timestamp("2024-01-01 09:30", tz="UTC")).any()


def test_initial_border_has_empty_context():
    # Dado um M1 no comeco da serie, sem nenhum H1 fechado antes dele
    h1 = make_candles("2024-01-01 09:00", periods=2, freq_min=60)
    m1 = make_candles("2024-01-01 09:00", periods=3, freq_min=1)  # 09:00, 09:01, 09:02

    # Quando alinha
    aligned = align_multitimeframe({"H1": h1, "M1": m1})

    # Entao a borda inicial fica sem contexto (NaN), nunca com o H1 em formacao.
    assert aligned["h1_open"].isna().all()


def test_first_call_downloads_and_writes_cache(tmp_path):
    # Dado que nao existe cache em disco
    source = FakeCandleSource({"M1": make_candles("2024-01-01 11:00", periods=10, freq_min=1)})

    # Quando o sistema busca os candles
    result = fetch_candles("EURUSD", ["M1"], count=10, client=source, data_dir=tmp_path, now=NOW)

    # Entao baixa do MT5 e grava o parquet na pasta de dados.
    assert source.calls == 1
    assert (tmp_path / "EURUSD_M1.parquet").is_file()
    assert len(result["M1"]) == 10


def test_second_call_reads_cache_without_redownload(tmp_path):
    # Dado um cache valido ja gravado
    source = FakeCandleSource({"M1": make_candles("2024-01-01 11:00", periods=10, freq_min=1)})
    fetch_candles("EURUSD", ["M1"], count=10, client=source, data_dir=tmp_path, now=NOW)
    assert source.calls == 1

    # Quando o sistema busca de novo
    result = fetch_candles("EURUSD", ["M1"], count=10, client=source, data_dir=tmp_path, now=NOW)

    # Entao le do cache e nao chama o MT5.
    assert source.calls == 1  # nao aumentou
    assert len(result["M1"]) == 10


def test_stale_cache_is_revalidated_automatically(tmp_path):
    # Dado um cache cujo ultimo candle ficou velho em relacao ao `now`
    source = FakeCandleSource({"M1": make_candles("2024-01-01 11:00", periods=10, freq_min=1)})
    fetch_candles("EURUSD", ["M1"], count=10, client=source, data_dir=tmp_path, now=NOW)
    assert source.calls == 1

    # Quando busca com um `now` bem depois (cache desatualizado)
    later = datetime(2024, 1, 2, 12, 0, tzinfo=UTC)
    fetch_candles("EURUSD", ["M1"], count=10, client=source, data_dir=tmp_path, now=later)

    # Entao rebaixa sozinho (chamou o MT5 de novo).
    assert source.calls == 2


def test_incomplete_cache_is_revalidated_automatically(tmp_path):
    # Dado um cache com menos candles do que o pedido depois
    source = FakeCandleSource({"M1": make_candles("2024-01-01 11:00", periods=20, freq_min=1)})
    fetch_candles("EURUSD", ["M1"], count=5, client=source, data_dir=tmp_path, now=NOW)
    assert source.calls == 1

    # Quando pede mais candles do que o cache cobre
    fetch_candles("EURUSD", ["M1"], count=15, client=source, data_dir=tmp_path, now=NOW)

    # Entao rebaixa sozinho.
    assert source.calls == 2


def test_corrupted_cache_is_treated_as_invalid(tmp_path):
    # Dado um parquet corrompido no lugar do cache
    cache = tmp_path / "EURUSD_M1.parquet"
    cache.write_bytes(b"not a parquet file")
    source = FakeCandleSource({"M1": make_candles("2024-01-01 11:00", periods=10, freq_min=1)})

    # Quando busca os candles
    result = fetch_candles("EURUSD", ["M1"], count=10, client=source, data_dir=tmp_path, now=NOW)

    # Entao trata como invalido e rebaixa, sem propagar erro de leitura cru.
    assert source.calls == 1
    assert len(result["M1"]) == 10


def test_fetch_failure_raises_named_cause_without_partial_cache(tmp_path):
    # Dado uma fonte que falha no meio da extracao
    source = FakeCandleSource({"M1": make_candles("2024-01-01 11:00", periods=10, freq_min=1)}, fail=True)

    # Quando busca os candles, entao erra com causa nomeada e nao grava cache parcial.
    with pytest.raises(VisionError, match="failed to fetch") as exc:
        fetch_candles("EURUSD", ["M1"], count=10, client=source, data_dir=tmp_path, now=NOW)
    assert exc.value.reason == REASON_FETCH_FAILED
    assert not (tmp_path / "EURUSD_M1.parquet").exists()


def test_empty_history_raises_named_cause(tmp_path):
    # Dado uma fonte sem historico para o timeframe pedido
    source = FakeCandleSource({"H1": make_candles("2024-01-01 08:00", periods=3, freq_min=60)})

    # Quando pede um timeframe sem dados (M1), entao erra com empty_history.
    with pytest.raises(VisionError, match="empty history") as exc:
        fetch_candles("EURUSD", ["M1"], count=10, client=source, data_dir=tmp_path, now=NOW)
    assert exc.value.reason == REASON_EMPTY_HISTORY


def test_each_stage_is_logged(tmp_path, caplog):
    # Dado uma busca seguida de re-leitura do cache e um alinhamento
    source = FakeCandleSource({"M1": make_candles("2024-01-01 11:00", periods=10, freq_min=1)})
    with caplog.at_level(logging.INFO, logger="argus"):
        fetch_candles("EURUSD", ["M1"], count=10, client=source, data_dir=tmp_path, now=NOW)  # miss
        result = fetch_candles("EURUSD", ["M1"], count=10, client=source, data_dir=tmp_path, now=NOW)  # hit
        align_multitimeframe(result)

    messages = [record.message for record in caplog.records]
    # Entao cada etapa registra log estruturado (cache miss, cache hit, alinhamento).
    assert any("cache miss" in m for m in messages)
    assert any("cache hit" in m for m in messages)
    assert any("aligned multi-timeframe" in m for m in messages)


def test_unknown_timeframe_is_rejected(tmp_path):
    source = FakeCandleSource({"M1": make_candles("2024-01-01 11:00", periods=10, freq_min=1)})
    with pytest.raises(VisionError, match="unknown timeframe") as exc:
        fetch_candles("EURUSD", ["M3"], count=10, client=source, data_dir=tmp_path, now=NOW)
    assert exc.value.reason == REASON_UNKNOWN_TIMEFRAME
