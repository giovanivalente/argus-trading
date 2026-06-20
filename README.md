# Argus Trading

Robô de trading para **EURUSD** que junta duas camadas de decisão: matemática pura (Smart
Money Concepts, multi-timeframe) acha zonas de liquidez; um LLM (Claude) filtra o contexto
macro antes de liberar a entrada. A v1 roda **só em backtest** — sem dinheiro real.

> Requer **Windows** (o pacote `MetaTrader5` é Windows-only) e um terminal MetaTrader 5
> instalado e logado.

## Início rápido

```powershell
uv sync                    # instala dependências e expõe o comando `argus`
uv run argus check         # smoke test: carrega config, conecta no MT5, loga — sem operar
uv run pytest              # roda a suite de testes
uv run ruff check .        # lint
```

Configure antes:

- `config.toml` — parâmetros da estratégia (símbolo, timeframes, risco). Já versionado.
- `.env` — segredos (`MT5_LOGIN`, `MT5_PASSWORD`, `MT5_SERVER`). Copie de `.env.example`.

O `argus check` valida tudo sem mandar ordem. Códigos de saída: `0` ok, `1` config
inválida, `2` MT5 falhou.
