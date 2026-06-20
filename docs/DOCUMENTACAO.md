# Argus Trading — Documentação do projeto

Esta é a documentação de leitura do Argus: dá pra entender o que o projeto é, como ele
funciona e como rodá-lo **sem precisar abrir o código**. Para detalhes de implementação,
os arquivos em `.specify/docs/` (ARCHITECTURE, CODEBASE_GUIDE, TESTING, domain) descem ao
nível de linha.

Índice:

- [O que é o Argus](#o-que-é-o-argus)
- [A ideia central: duas camadas de decisão](#a-ideia-central-duas-camadas-de-decisão)
- [O funil de 4 estados](#o-funil-de-4-estados)
- [Como o projeto está estruturado](#como-o-projeto-está-estruturado)
- [O que já funciona hoje](#o-que-já-funciona-hoje)
- [Como rodar](#como-rodar)
- [Configuração](#configuração)
- [Os módulos, um a um](#os-módulos-um-a-um)
- [Decisões de design que valem entender](#decisões-de-design-que-valem-entender)
- [O roadmap em fases](#o-roadmap-em-fases)
- [Glossário](#glossário)

---

## O que é o Argus

O Argus é um robô de trading para o par **EURUSD**. Ele lê o gráfico de preços, procura
zonas onde o "dinheiro institucional" costuma operar (a leitura chamada de Smart Money
Concepts), e usa um modelo de linguagem (Claude) como filtro de contexto macroeconômico
antes de liberar uma entrada.

Na versão 1 ele roda **só em backtest** — quer dizer, sobre histórico, sem dinheiro real e
sem mandar ordem pra corretora de verdade. A meta da v1 é provar, com números, se a
estratégia se sustenta antes de pensar em conta demo ou real.

Duas restrições moldam tudo:

- **Windows nativo.** O robô conversa com o terminal MetaTrader 5, e o pacote `MetaTrader5`
  do Python só existe no Windows. Por isso o ambiente de runtime é Windows, não Linux.
- **Determinismo.** Um backtest tem que dar o mesmo resultado toda vez que roda. Isso
  obriga o projeto a evitar duas armadilhas: olhar o futuro (look-ahead) e depender de
  dados que mudam entre execuções. As duas têm solução desenhada no código (ver
  [Decisões de design](#decisões-de-design-que-valem-entender)).

## A ideia central: duas camadas de decisão

A aposta do Argus é juntar duas coisas que costumam viver separadas:

**Camada matemática (pura, em pandas).** Lê os candles em vários timeframes (H1, M15, M1) e
detecta estruturas de mercado de forma vetorial: rompimentos de estrutura (BOS/CHoCH),
Order Blocks e Fair Value Gaps. É determinística e rápida — não tem "achismo", é cálculo
sobre os preços.

**Camada de contexto (o LLM).** Antes de uma zona virar trade, o Argus consulta o contexto
macro (calendário econômico) e, no modo ao vivo, pergunta ao Claude se o cenário aprova a
entrada. A ideia é que a matemática acha *onde* operar, e o filtro macro decide *se agora é
hora*. No backtest, esse filtro vira uma regra determinística (veta perto de evento de alto
impacto) pra manter a reprodutibilidade.

A sacada de arquitetura é **separar a análise lenta da execução rápida**. Consultar um LLM
leva segundos; boletar uma ordem precisa ser instantâneo. Se as duas coisas ficassem no
mesmo passo, a consulta ao Claude adicionaria latência bem na hora de entrar. O funil
resolve isso.

## O funil de 4 estados

A execução passa por quatro estados em sequência. Cada um faz uma coisa e entrega pro
próximo:

```
Radar  ──►  Check-in  ──►  Passe Livre (TTL 60min)  ──►  Sniper
```

1. **Radar** — a varredura lenta. Cruza o viés macro do H1 com as zonas SMC do M15. Se a
   zona está alinhada ao viés, abre uma "vigília" sobre ela. Zona contra o viés é ignorada.
2. **Check-in** — o filtro macro. Olha o calendário econômico (e o Claude, ao vivo). Se
   aprova, a vigília ganha um **Passe Livre**.
3. **Passe Livre** — a aprovação tem prazo de validade (TTL de 60 minutos). Dentro dessa
   janela a vigília está pronta pra disparar. Se o TTL expira sem gatilho, a vigília é
   cancelada e volta ao Radar.
4. **Sniper** — a execução rápida. Monitora o timeframe de entrada (M1) e, no momento que o
   gatilho aparece (um ChoCh confirmando), calcula stop loss e tamanho de posição por % de
   risco e bola a ordem — desde que a relação risco/retorno seja pelo menos a mínima
   configurada (1:2).

O ponto: quando o Sniper precisa agir, a decisão macro já foi tomada lá atrás, no Check-in.
A parte lenta acontece com folga; a parte rápida só dispara.

## Como o projeto está estruturado

Pacote Python em `src/argus/`, instalado com **uv**. O ponto de entrada é o comando `argus`.

```
src/argus/
  __init__.py          versão do pacote
  cli.py               comando `argus` e o subcomando `check`
  config.py            carrega config.toml + .env, valida tudo
  logging_setup.py     logger JSONL rotativo + console
  mt5_connection.py    conecta/loga no terminal MT5
  vision.py            extrai candles, faz cache e alinha timeframes
  (math.py)            detecção SMC — ainda não criado (fase F2)
  (oracle.py)          calendário + filtro macro — fase F4
  (sniper.py)          execução e risco — fase F5
config.toml            parâmetros da estratégia (versionado)
.env                   segredos (fora do git)
tests/                 suite pytest + duble FakeMT5
.specify/docs/         documentação técnica gerada do código
specs/                 a épica e as specs por fase
```

## O que já funciona hoje

O projeto é construído por fases (F0 até F6). O estado atual:

| Fase | Entrega | Situação |
|---|---|---|
| F0 | Bootstrap: config, logging, conexão MT5, CLI | ✅ Pronto |
| F1 | `vision.py`: extração de candles + cache + alinhamento multi-TF | ✅ Pronto |
| F2 | `math.py`: detecção SMC (BOS/CHoCH, OB, FVG) | Não iniciado |
| F3 | Máquina de estados + motor de backtest (Radar) | Não iniciado |
| F4 | `oracle.py`: calendário macro + filtro (Claude / regra) | Não iniciado |
| F5 | `sniper.py`: execução + risco | Não iniciado |
| F6 | Backtest E2E + relatório + paper demo | Não iniciado |

Na prática: dá pra **conectar no MT5, validar a config e baixar/alinhar candles**. A lógica
de trading em si (detectar zonas, rodar o funil, boletar) ainda não existe — entra fase a
fase. As assinaturas dos módulos futuros são o contrato entre as fases.

## Como rodar

Pré-requisitos: Windows, terminal MetaTrader 5 instalado e logado, e o gerenciador **uv**.

```powershell
uv sync                    # instala dependências e expõe o comando `argus`
uv run argus check         # smoke test: carrega config, conecta no MT5, loga — sem operar
uv run pytest              # roda a suite de testes
uv run ruff check .        # lint
uv run ruff format .       # formata
```

O `argus check` é o teste de fumaça da fundação: prova que a config está completa e que o
MT5 conecta, **sem mandar nenhuma ordem**. Ele usa códigos de saída pra dizer o que deu
errado:

- `0` — tudo certo, MT5 conectou.
- `1` — config inválida (algum campo faltando ou inválido).
- `2` — falha na conexão com o MT5.

Os testes **não** precisam do MT5 real: eles injetam um duble (`FakeMT5`) no lugar do
terminal. Só o `argus check` de verdade exige o terminal aberto.

## Configuração

A config vem de **duas fontes separadas**, de propósito:

**`config.toml`** (versionado no git) — os parâmetros da estratégia, nada secreto:

| Seção | Campo | Default | Significado |
|---|---|---|---|
| `market` | `symbol` | EURUSD | O ativo (único na v1) |
| `market` | `bias_timeframe` | H1 | Timeframe do viés macro |
| `market` | `zone_timeframe` | M15 | Onde nascem as zonas SMC |
| `market` | `sniper_timeframe` | M1 | Timeframe de execução (M1 ou M5) |
| `risk` | `percent_per_trade` | 1.0 | % do capital arriscado por trade |
| `risk` | `min_rr` | 2.0 | Risco/retorno mínimo pra abrir |
| `funnel` | `approval_ttl_min` | 60 | Validade da aprovação macro (min) |
| `funnel` | `veto_window_min` | 30 | Janela ± em torno de evento de alto impacto |

**`.env`** (fora do git, ver `.env.example`) — os segredos:

- `MT5_LOGIN`, `MT5_PASSWORD`, `MT5_SERVER` — credenciais da conta MT5, obrigatórias.
- `CLAUDE_API_KEY` — opcional até a fase F4 (só o modo ao vivo usa).

Segredo **nunca** entra no `config.toml`. Se qualquer campo obrigatório faltar, o carregador
falha na hora dizendo **qual** campo está ausente — nunca segue com valor vazio. `MT5_LOGIN`
não-numérico também é rejeitado com mensagem clara.

## Os módulos, um a um

### `config` — carregar e validar parâmetros
Lê `config.toml` e `.env`, valida campo a campo e devolve um objeto `Config` imutável
(`Market`, `Risk`, `Funnel`, `Secrets`). A regra é falhar rápido nomeando a causa: se faltar
uma seção, um campo, ou o login não for numérico, levanta `ConfigError` com a mensagem
exata. Nada de default silencioso.

### `mt5_connection` — falar com o terminal
Abre o terminal MT5 (`initialize`) e autentica (`login`). O detalhe importante é que o
cliente MT5 é **injetável**: em produção ele importa o pacote real só na hora (import
tardio); nos testes recebe um `FakeMT5`. Assim todo módulo importa em qualquer SO e dá pra
testar sem o terminal.

Quando falha, distingue a causa: `terminal_unavailable` (o terminal não abriu) ou
`login_refused` (credenciais recusadas). No caso do login recusado, desliga o terminal antes
de errar — nunca deixa conexão pela metade.

### `logging_setup` — log estruturado
Cada evento vira **uma linha JSON** em `logs/argus.jsonl` (mais o console). Campos fixos
(`ts`, `level`, `logger`, `msg`) mais qualquer coisa passada em `extra={...}`. Isso deixa o
log filtrável com grep ou pandas, sem precisar de banco. O arquivo rotaciona (5 MB, 3
backups) e a configuração é idempotente — chamar de novo não duplica handler.

### `cli` — o comando `argus`
Hoje só tem o subcomando `check` (o smoke test). É a porta de entrada do robô; os comandos
de backtest entram nas fases seguintes.

### `vision` — trazer e alinhar candles (F1, pronto)
Faz três coisas:

1. **Extrai** candles de cada timeframe do MT5 (via uma fonte de candles injetável, mesmo
   padrão do `mt5_connection`).
2. **Cacheia** em disco como parquet (`data/EURUSD_M1.parquet` etc.). Baixa do broker uma
   vez e relê do arquivo nas próximas. A escrita é atômica (grava num `.tmp` e renomeia só no
   fim), então uma falha no meio nunca deixa cache corrompido. O cache é revalidado: se está
   velho ou tem candles de menos, re-baixa.
3. **Alinha** os timeframes **sem look-ahead**. Cada candle do timeframe base (M1) só
   enxerga o contexto dos timeframes superiores **já fechados** no seu início. Tecnicamente,
   um `merge_asof` casando pelo momento de fechamento do candle superior — equivalente a um
   `shift(1)`. Um candle de H1 ainda em formação nunca vaza pra decisão do M1. Esse é o
   coração do anti-look-ahead, e tem teste dedicado provando que não vaza.

### Módulos futuros (contrato definido, lógica pendente)
- **`math`** (F2) — detecção SMC vetorial: estrutura de mercado, Order Blocks, Fair Value
  Gaps, ChoCh.
- **`oracle`** (F4) — monta o contexto macro do calendário MT5 e decide a aprovação: regra
  determinística no backtest, consulta ao Claude no modo ao vivo.
- **`sniper`** (F5) — calcula stop loss e tamanho por % de risco, exige RR ≥ mínimo e bola a
  ordem (simulada no backtest).

## Decisões de design que valem entender

Algumas escolhas se repetem pelo código e explicam o "porquê" de várias coisas:

- **Dependência externa = interface injetável + import tardio.** Tudo que toca SO ou rede
  (MT5 hoje, Claude na F4) fica atrás de um `Protocol` e é importado *dentro* da função, não
  no topo do arquivo. Resultado: qualquer módulo importa em qualquer SO, e os testes usam
  dubles em vez do recurso real.

- **Import absoluto sempre** (`from argus.config import ...`). Um teste protege contra
  ciclos de import e exige que cada módulo importe isolado.

- **Fail-fast com causa nomeada.** Validação que falha diz *qual* campo ou causa quebrou,
  com exceção própria (`ConfigError`, `MT5ConnectionError` com `.reason`). Nunca um default
  vazio nem um traceback solto. Cada validação tem teste negativo casando a mensagem.

- **Config externa, nada hardcoded.** Símbolo, timeframes, risco, TTL — tudo vem de arquivo.
  Trocar a estratégia é editar o `config.toml`, não o código.

- **Cache em parquet pra determinismo.** O histórico do broker pode mudar entre execuções;
  salvar em disco congela os dados, então o backtest sempre vê a mesma coisa.

- **Sem banco, sem frontend.** Os dados vêm do MT5; o estado fica em memória e arquivo. A v1
  é CLI + logs.

## O roadmap em fases

Cada fase vira uma spec e uma implementação independentes, em cadeia (cada uma depende da
anterior). A fonte de produto é a épica em `specs/001-epic-argus-trading/`.

- **F0 — Bootstrap** ✅: ambiente Windows + uv, config externa, logging, conexão MT5, smoke
  test. Pronto quando o `argus check` conecta e a config vem de fonte externa.
- **F1 — Vision** ✅: extração de candles H1/M15/M1, cache parquet, alinhamento sem
  look-ahead. Pronto quando o teste prova que nenhum candle vê timeframe superior em
  formação.
- **F2 — Math**: detecção SMC (BOS/CHoCH, Order Blocks, FVG, ChoCh) vetorial, com a
  definição de cada padrão fixada (SMC é subjetivo, então a regra precisa ser explícita).
- **F3 — Backtest + Radar**: máquina de 4 estados explícita e o motor que percorre o
  histórico candle a candle sem look-ahead, disparando as transições.
- **F4 — Oracle**: o Check-in. Ponte do calendário econômico do MT5 pra arquivo, leitura no
  Python, regra determinística no backtest e consulta ao Claude ao vivo, mais o TTL de 60
  min.
- **F5 — Sniper**: gatilho no ChoCh, cálculo de SL e sizing por risco, boletagem simulada.
- **F6 — E2E**: backtest dos últimos 2 anos de EURUSD, relatório (profit factor, win rate,
  drawdown, etc.) e setup de paper demo.

## Glossário

| Termo | Significado |
|---|---|
| **SMC** | Smart Money Concepts — leitura de estrutura e liquidez institucional. |
| **Viés (bias)** | Direção macro lida no H1. |
| **Zona** | Order Block ou Fair Value Gap detectado no M15. |
| **OB** | Order Block: último candle contrário antes de um impulso que rompe a estrutura. |
| **FVG** | Fair Value Gap: desequilíbrio entre 3 candles (ex.: máxima do 1º < mínima do 3º = FVG de alta). |
| **BOS / CHoCH** | Break of Structure / Change of Character — eventos de estrutura. |
| **ChoCh (execução)** | CHoCH no timeframe do Sniper; é o gatilho da entrada. |
| **Vigília** | Uma zona alinhada ao viés, em observação dentro do funil. |
| **Funil** | A máquina de 4 estados: Radar → Check-in → Passe Livre → Sniper. |
| **TTL** | Prazo de validade da aprovação macro (60 min). |
| **Veto macro** | Bloqueio de entrada perto de evento econômico de alto impacto. |
| **Look-ahead** | Olhar dado do futuro por engano; o pecado capital de um backtest. |
| **Backtest** | Rodar a estratégia sobre histórico, sem dinheiro real, de forma determinística. |
| **RR** | Risk/Reward — relação risco/retorno de um trade. |

---

> Esta doc é uma leitura de alto nível. Para o nível de implementação (linha a linha,
> padrões de código, testes), veja `.specify/docs/`: `ARCHITECTURE.md`, `CODEBASE_GUIDE.md`,
> `TESTING.md`, `domain.md`. A fonte de produto (decisões D-001..D-018, requisitos) está em
> `specs/001-epic-argus-trading/`.
