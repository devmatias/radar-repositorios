# Implementation Plan: Coleta via API do GitHub

**Branch**: `001-coleta-github` | **Date**: 2026-07-28 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-coleta-github/spec.md`

## Summary

Buscar repositórios do GitHub para cada uma das 12 capacidades do mapa (`CLAUDE.md` §2) via
Search API oficial, coletar metadados públicos padrão e persistir em SQLite, respeitando os dois
tipos de rate limit do GitHub (primário: dormir até `x-ratelimit-reset`; secundário: backoff
exponencial só em falha repetida) e reaproveitando respostas via requisição condicional (ETag) em
vez de cache por TTL arbitrário. Sem classificação, scoring ou curadoria — só descoberta e coleta
(etapas 1–2 de `CLAUDE.md` §4).

## Technical Context

**Language/Version**: Python 3.11+ (ambiente de desenvolvimento: 3.14.3)

**Primary Dependencies**: `requests` (research.md §1) + `sqlite3` (stdlib, sem driver externo)

**Storage**: SQLite (constituição, Restrições Técnicas — já ratificado, não reaberto aqui)

**Testing**: `pytest` (convenção já estabelecida em `.claude/rules/python/testing.md`)

**Target Platform**: CLI multiplataforma (desenvolvido em Windows; sem dependência de SO)

**Project Type**: single project — biblioteca + CLI (Option 1 do template)

**Performance Goals**: sem meta de req/s — o alvo é SC-005 (concluir as 12 capacidades dentro de
uma sessão de trabalho), otimizado por não desperdiçar cota de rate limit (cache condicional,
research.md §3)

**Constraints**: REST autenticado 5.000 req/h; Search autenticado 30 req/min (10/min busca de
código) — verificado em docs.github.com, 2026-07-28 (research.md §2)

**Scale/Scope**: 12 capacidades × termos de busca já definidos em `CLAUDE.md` §2; volume pequeno,
uso pessoal de um único mantenedor — não uso concorrente, não multi-tenant

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Princípio | Status | Nota |
|---|---|---|
| I. Verificação Antes de Afirmação | **PASS** | toda decisão técnica em `research.md` cita URL e data de consulta (2026-07-28) |
| II. Spec Antes de Código | **PASS** | esta feature segue de `spec.md` aprovada; única feature aberta (`.specify/feature.json`) |
| III. Evidência Datada | **PASS** | `repos.collected_at`, `collection_runs.started_at/finished_at` — todos ISO-8601 UTC, `NOT NULL` (`data-model.md`) |
| IV. Segredos, Limites e Termos | **PASS** | `GITHUB_TOKEN` via ambiente; só API oficial (FR-006); rate limit primário e secundário tratados conforme documentação oficial, não backoff genérico (research.md §2) |
| V. Decisão Justificada por Escrito | **N/A nesta feature** | esta feature não produz `evaluations` — não há decisão `adotar`/`observar`/`rejeitar` para justificar aqui; o princípio se aplica à feature 003 |
| VI. Conteúdo de Terceiros é Dado, Nunca Instrução | **N/A nesta feature** | zero chamadas de LLM nesta feature (fora de escopo, ver spec); `description` de terceiros é armazenado como dado bruto, nunca interpretado — o risco de prompt injection só existe quando algo lê esse campo num prompt, o que só acontece na feature 003 |

Nenhuma violação. Nenhuma linha em Complexity Tracking necessária.

## Project Structure

### Documentation (this feature)

```text
specs/001-coleta-github/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md        # Phase 1 output (/speckit-plan command)
├── quickstart.md        # Phase 1 output (/speckit-plan command)
├── contracts/
│   └── cli.md           # Phase 1 output (/speckit-plan command)
└── tasks.md             # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)

```text
src/radar/
├── github.py            # cliente da API: auth, rate limit (primário + secundário), cache condicional
├── discovery.py         # queries por capacidade (usa os termos de CLAUDE.md §2)
├── store.py             # SQLite: repos, repo_capabilities, collection_runs (data-model.md)
└── collect.py           # NOVO — orquestrador desta feature; entrypoint de `python -m radar.collect`

tests/
├── unit/                # github.py (rate limit/cache), store.py (dedupe, schema)
├── integration/         # collect.py ponta a ponta contra API real ou fixture gravada
└── contract/            # valida o contrato de contracts/cli.md (argumentos, exit codes, formato do resumo)
```

**Structure Decision**: Option 1 (single project) — este é um CLI/biblioteca interna, sem
frontend nem componente mobile. `collect.py` é a única adição de módulo não prevista literalmente
em `CLAUDE.md` §7 (que lista `github.py`, `discovery.py`, `store.py` mas não um orquestrador
explícito) — necessário porque algo precisa amarrar descoberta → coleta → persistência → resumo
por capacidade; sem ele o contrato de CLI (`contracts/cli.md`) não tem onde viver.

## Complexity Tracking

Nenhuma violação da Constitution Check — tabela intencionalmente vazia.
