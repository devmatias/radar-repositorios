# Implementation Plan: Avaliação — classificação por LLM e rubrica

**Branch**: `003-avaliacao` | **Date**: 2026-07-29 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/003-avaliacao/spec.md`

## Summary

Classificar, em lote, os repositórios sobreviventes e enriquecidos por `002-triagem` nas 12
capacidades de `CLAUDE.md` §2, extraindo o que fazem/como integram/requisitos; em seguida aplicar
os eixos técnico e de negócio da rubrica (`CLAUDE.md` §3.1/§3.2 — o terceiro eixo, construir-ou-
contratar, é decisão por capacidade e continua manual, fora desta feature) e gravar decisão
(`adotar`/`observar`/`rejeitar`)
justificada em `evaluations`, usando avaliações anteriores da mesma capacidade como contexto de
calibração. Provedor de LLM: **Gemini API como principal (gratuito), OpenRouter como fallback
(gratuito)** — decisão do usuário, ver research.md §1.

## Technical Context

**Language/Version**: Python 3.11+ (mesmo ambiente das features `001`/`002`)

**Primary Dependencies**: `google-genai` (SDK oficial do Gemini API, research.md §1) e `openai`
(usado como cliente HTTP compatível contra o OpenRouter via `base_url`, research.md §2) — ambos
novos nesta feature; `requests`/`python-dotenv` já existentes reaproveitados

**Storage**: SQLite — tabela `evaluations`, prevista em `CLAUDE.md` §7 desde a primeira versão do
documento mas **nunca materializada em código** (`001`/`002` não a tocaram); esta é a feature que a
cria de fato (`data-model.md`)

**Testing**: `pytest` + `responses` (para o cliente HTTP) — chamadas ao `google-genai`/`openai`
mockadas via monkeypatch do cliente, mesma convenção das features anteriores

**Target Platform**: CLI multiplataforma (mesmo alvo de `001`/`002`)

**Project Type**: single project — biblioteca + CLI (Option 1, mesma escolha das features
anteriores)

**Performance Goals**: sem meta de req/s — o alvo é processar, em lotes, o volume de sobreviventes
deixado por `002-triagem` dentro dos limites gratuitos diários dos dois provedores (research.md §1
e §2), sem gerar nenhum custo

**Constraints**: tier gratuito do Gemini API (limites exatos de RPM/RPD variam por conta, visíveis
só no painel do usuário — research.md §1); tier gratuito do OpenRouter: 20 req/min, 50 req/dia sem
compra prévia (verificado via API real, research.md §2) — ambos exigem que o **lote** (não o
repositório) seja a unidade de custo, reforçando FR-003 do spec

**Scale/Scope**: centenas de repositórios sobreviventes de `002-triagem` × até 12 capacidades;
mesmo perfil de uso pessoal de mantenedor único das features anteriores

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Princípio | Status | Nota |
|---|---|---|
| I. Verificação Antes de Afirmação | **PASS** | toda decisão de provedor/SDK em `research.md` cita URL e data de consulta real (2026-07-29), incluindo uma chamada real à API do OpenRouter (não só a doc) para listar modelos gratuitos vigentes |
| II. Spec Antes de Código | **PASS** | segue de `spec.md` aprovado (checklist 16/16); única feature aberta (`.specify/feature.json`) |
| III. Evidência Datada | **PASS** | `evaluations.evaluated_at`/`expires_at` — ISO-8601 UTC, `NOT NULL` quando aplicável (`data-model.md`) |
| IV. Segredos, Limites e Termos | **PASS** | `GEMINI_API_KEY`/`OPENROUTER_API_KEY` via ambiente, nunca versionados (`.env.example` atualizado); nenhuma chamada além das APIs oficiais dos dois provedores |
| V. Decisão Justificada por Escrito | **PASS — é o núcleo desta feature** | FR-007/FR-009 implementam o princípio diretamente: toda avaliação com motivo escrito, calibrada por avaliações anteriores da mesma capacidade |
| VI. Conteúdo de Terceiros é Dado, Nunca Instrução | **PASS — risco real pela primeira vez nesta feature** | é a primeira feature que efetivamente envia README/LICENSE/manifesto de terceiros para dentro de um prompt de LLM; FR-011 exige delimitação explícita do conteúdo externo no prompt e instrução ao modelo para ignorar diretivas nele contidas (research.md §3 detalha a mitigação) |

Nenhuma violação. Nenhuma linha em Complexity Tracking necessária.

## Project Structure

### Documentation (this feature)

```text
specs/003-avaliacao/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md         # Phase 1 output (/speckit-plan command)
├── quickstart.md         # Phase 1 output (/speckit-plan command)
├── contracts/
│   └── cli.md             # Phase 1 output (/speckit-plan command)
└── tasks.md               # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)

```text
src/radar/
├── llm.py                # NOVO — cliente com cadeia de fallback (Gemini → OpenRouter, research.md §1-2)
├── classify.py            # LLM: repositório → capacidade(s) + resumo (etapa 5, já previsto em CLAUDE.md §7)
├── score.py                # rubrica de 3 eixos + decisão justificada (etapa 6, já previsto em CLAUDE.md §7)
├── store.py                 # (extensão) tabela `evaluations` — prevista desde CLAUDE.md §7 original, nunca criada em código
└── evaluate.py                # NOVO — orquestrador desta feature; entrypoint de `python -m radar.evaluate`

tests/
├── unit/                # classify.py/score.py (prompt injection, seleção de capacidade, rubrica), llm.py (fallback)
├── integration/         # evaluate.py ponta a ponta contra fixtures gravadas (sem chamada real a LLM)
└── contract/            # valida contracts/cli.md (argumentos, exit codes, formato do resumo)
```

**Structure Decision**: Option 1 (single project), mesma escolha das features anteriores.
`classify.py` e `score.py` já estavam previstos em `CLAUDE.md` §7 antes desta feature existir;
`llm.py` (cliente com fallback, compartilhado pelos dois) e `evaluate.py` (orquestrador/CLI) são as
duas adições não previstas literalmente — mesmo papel que `collect.py`/`triage.py` tiveram nas
features anteriores.

## Complexity Tracking

Nenhuma violação da Constitution Check — tabela intencionalmente vazia.
