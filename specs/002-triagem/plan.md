# Implementation Plan: Triagem — filtro heurístico e enriquecimento

**Branch**: `002-triagem` | **Date**: 2026-07-29 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/002-triagem/spec.md`

## Summary

Aplicar, sobre os repositórios já coletados pela feature `001-coleta-github`, um filtro heurístico
barato (arquivado, sem push há >12 meses, licença bloqueada, sem README, fork sem contribuição
própria — CLAUDE.md §4 etapa 3) antes de qualquer chamada de LLM, e para os sobreviventes baixar
README, LICENSE e manifesto via `raw.githubusercontent.com` sem clonar (etapa 4). A detecção de
"sem README" e o download do conteúdo compartilham a mesma chamada à Contents API (research.md
§1); a detecção de fork usa `GET /repos/{owner}/{repo}` + Compare API (research.md §2).

## Technical Context

**Language/Version**: Python 3.11+ (mesmo ambiente da feature `001-coleta-github`)

**Primary Dependencies**: `requests` (reaproveita `radar.github.GitHubClient`, estendido com
métodos novos — nenhuma dependência nova)

**Storage**: SQLite — duas tabelas novas (`screening_results`, `enriched_content`, ver
`data-model.md`); `repos`/`repo_capabilities`/`collection_runs`/`http_cache` reaproveitadas sem
alteração

**Testing**: `pytest` + `responses` (mesma convenção de `001-coleta-github`)

**Target Platform**: CLI multiplataforma (mesmo alvo de `001-coleta-github`)

**Project Type**: single project — biblioteca + CLI (Option 1 do template, mesma escolha de `001`)

**Performance Goals**: sem meta de req/s — o alvo é processar o volume já coletado por `001`
(ex.: 249 repositórios só na capacidade `audio`) dentro de uma sessão de trabalho, sem estourar o
limite REST de 5.000 req/h (cada repositório sobrevivente aos critérios só-de-metadados consome no
máximo 3 chamadas de API: detalhe do repo, contents, e compare quando aplicável — mais até 3
downloads via CDN separados do rate limit da API, research.md §4)

**Constraints**: REST autenticado 5.000 req/h (mesmo limite de `001`, reaproveitado);
`raw.githubusercontent.com` não expõe headers de rate limit (verificado empiricamente 2026-07-29,
research.md §4) — tratado defensivamente, sem assumir ausência de limite

**Scale/Scope**: centenas de repositórios já coletados por `001` × até 12 capacidades; uso pessoal
de um único mantenedor, execução manual — mesmo perfil de `001`

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Princípio | Status | Nota |
|---|---|---|
| I. Verificação Antes de Afirmação | **PASS** | toda decisão técnica em `research.md` cita URL e data de consulta (2026-07-29), incluindo uma lacuna documentada honestamente (rate limit de `raw.githubusercontent.com` não confirmado por fonte, tratado defensivamente em vez de assumido) |
| II. Spec Antes de Código | **PASS** | segue de `spec.md` aprovado (checklist 16/16); única feature aberta (`.specify/feature.json` aponta para `specs/002-triagem`) |
| III. Evidência Datada | **PASS** | `screening_results.screened_at`, `enriched_content.enriched_at` — ambos ISO-8601 UTC, `NOT NULL` (`data-model.md`) |
| IV. Segredos, Limites e Termos | **PASS** | reaproveita `GITHUB_TOKEN` de `001`; só API oficial + `raw.githubusercontent.com` (domínio oficial do GitHub para conteúdo bruto, não é scraping de HTML — FR-010); nenhuma clonagem em nenhuma etapa (FR-010) |
| V. Decisão Justificada por Escrito | **N/A nesta feature** | `screening_results.reason` registra o critério objetivo do filtro heurístico, mas não é uma decisão `adotar`/`observar`/`rejeitar` de negócio — essa continua sendo produzida só pela feature `003-avaliacao` |
| VI. Conteúdo de Terceiros é Dado, Nunca Instrução | **PASS** | README/LICENSE/manifesto são armazenados como texto bruto em `enriched_content`; esta feature não os passa para nenhum LLM nem prompt — isso só acontece na classificação (feature `003`), que herda a obrigação de delimitar esse conteúdo como dado não confiável |

Nenhuma violação. Nenhuma linha em Complexity Tracking necessária.

## Project Structure

### Documentation (this feature)

```text
specs/002-triagem/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md         # Phase 1 output (/speckit-plan command)
├── quickstart.md         # Phase 1 output (/speckit-plan command)
├── contracts/
│   └── cli.md            # Phase 1 output (/speckit-plan command)
└── tasks.md              # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)

```text
src/radar/
├── filters.py           # NOVO — filtro heurístico (etapa 3, CLAUDE.md §7 já previa este nome)
├── enrich.py            # NOVO — README/LICENSE/manifesto via Contents API + raw.githubusercontent.com (etapa 4)
├── github.py            # (extensão) get_repo, get_root_contents, compare_commits — reaproveita GitHubClient
├── store.py             # (extensão) screening_results, enriched_content
└── triage.py            # NOVO — orquestrador desta feature; entrypoint de `python -m radar.triage`

tests/
├── unit/                # filters.py (cada critério isolado), enrich.py (seleção README/LICENSE/manifesto)
├── integration/         # triage.py ponta a ponta contra fixtures gravadas (responses)
└── contract/            # valida contracts/cli.md (argumentos, exit codes, formato do resumo)
```

**Structure Decision**: Option 1 (single project), mesma escolha de `001-coleta-github` — sem
frontend nem mobile. `filters.py` e `enrich.py` já estavam previstos em `CLAUDE.md` §7 antes desta
feature existir; `triage.py` é a única adição de módulo não prevista literalmente (mesmo papel que
`collect.py` teve para `001`: precisa de algo que amarre filtro → enriquecimento → persistência →
resumo por capacidade).

## Complexity Tracking

Nenhuma violação da Constitution Check — tabela intencionalmente vazia.
