# Implementation Plan: Curadoria — deduplicação, fichas e radar consolidado

**Branch**: `004-curadoria` | **Date**: 2026-07-29 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/004-curadoria/spec.md`

## Summary

Consolidar avaliações duplicadas (forks confirmados do mesmo upstream, mantendo o de maior sinal),
gerar uma ficha `docs/repos/<owner>__<name>.md` por par repositório+capacidade sobrevivente, e
atualizar `docs/radar.md` agrupando por capacidade os repositórios com decisão `adotar`. Relação de
fork verificável reaproveita `github.get_repo()` (já existe desde `002-triagem`, ETag-cacheado) em
vez de estender retroativamente o schema de `screening_results` — decisão registrada em
research.md §1, respondendo ao risco já sinalizado no checklist da spec.

## Technical Context

**Language/Version**: Python 3.11+ (mesmo ambiente das features anteriores)

**Primary Dependencies**: nenhuma nova — reaproveita `radar.github.GitHubClient`/`get_repo`
(`002-triagem`) e `radar.store` (leitura de `evaluations`/`repos`)

**Storage**: SQLite só para leitura (`evaluations`, `repos`) — esta feature não grava nenhuma
tabela nova; a saída é o sistema de arquivos (`docs/repos/*.md`, `docs/radar.md`), consistente com
CLAUDE.md §7 ("`specs/` é a especificação... `docs/` é o produto do radar")

**Testing**: `pytest` + `responses` (chamadas de `get_repo` mockadas) + `tmp_path` para geração de
arquivos, mesma convenção das features anteriores

**Target Platform**: CLI multiplataforma (mesmo alvo das features anteriores)

**Project Type**: single project — biblioteca + CLI (Option 1, mesma escolha das anteriores)

**Performance Goals**: sem meta de req/s — o alvo é publicar o conjunto de avaliações existentes
(dezenas a centenas de pares repositório+capacidade) dentro de uma sessão de trabalho; até 1
chamada a `get_repo` por repositório avaliado (majoritariamente `304` via `http_cache`, já
estabelecido em `002-triagem`, quando o repositório não mudou desde a última triagem)

**Constraints**: reaproveita o limite REST de 5.000 req/h já em uso pelas features anteriores;
nenhum novo limite introduzido

**Scale/Scope**: número de repositórios distintos com pelo menos uma avaliação em `evaluations`
(limitado pelo volume que `003-avaliacao` já produziu) — mesmo perfil de mantenedor único

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Princípio | Status | Nota |
|---|---|---|
| I. Verificação Antes de Afirmação | **PASS** | relação de fork vem de metadado real da API (`get_repo`), nunca suposta por nome/descrição; duplicidade sem essa confirmação é sinalizada, nunca afirmada como certa (FR-003, US4) |
| II. Spec Antes de Código | **PASS** | segue de `spec.md` aprovado (checklist 16/16); única feature aberta (`.specify/feature.json`) |
| III. Evidência Datada | **PASS** | ficha inclui `repos.collected_at` no cabeçalho (FR-005); nada exibido sem data de origem |
| IV. Segredos, Limites e Termos | **PASS** | reaproveita `GITHUB_TOKEN`; só API oficial (`get_repo`, já auditado em `002`); nenhum novo segredo |
| V. Decisão Justificada por Escrito | **N/A nesta feature** | esta feature não produz decisão nova (`adotar`/`observar`/`rejeitar`) — só publica o que `003-avaliacao` já decidiu e justificou; a sinalização de duplicidade suspeita (US4) carrega sua própria justificativa textual (nome/descrição similar), não é uma decisão da rubrica |
| VI. Conteúdo de Terceiros é Dado, Nunca Instrução | **N/A nesta feature** | zero chamadas de LLM aqui — o conteúdo da ficha vem de `tech_notes`/`business_notes`/`blockers`/`reason`, já sintetizados e sanitizados pela classificação/scoring (`003-avaliacao`); nenhum README bruto de terceiros é lido ou re-processado nesta feature |

Nenhuma violação. Nenhuma linha em Complexity Tracking necessária.

## Project Structure

### Documentation (this feature)

```text
specs/[###-feature]/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md        # Phase 1 output (/speckit-plan command)
├── quickstart.md        # Phase 1 output (/speckit-plan command)
├── contracts/           # Phase 1 output (/speckit-plan command)
└── tasks.md             # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)
<!--
  ACTION REQUIRED: Replace the placeholder tree below with the concrete layout
  for this feature. Delete unused options and expand the chosen structure with
  real paths (e.g., apps/admin, packages/something). The delivered plan must
  not include Option labels.
-->

```text
# [REMOVE IF UNUSED] Option 1: Single project (DEFAULT)
src/
├── models/
├── services/
├── cli/
└── lib/

tests/
├── contract/
├── integration/
└── unit/

# [REMOVE IF UNUSED] Option 2: Web application (when "frontend" + "backend" detected)
backend/
├── src/
│   ├── models/
│   ├── services/
│   └── api/
└── tests/

frontend/
├── src/
│   ├── components/
│   ├── pages/
│   └── services/
└── tests/

# [REMOVE IF UNUSED] Option 3: Mobile + API (when "iOS/Android" detected)
api/
└── [same as backend above]

ios/ or android/
└── [platform-specific structure: feature modules, UI flows, platform tests]
```

**Structure Decision**: [Document the selected structure and reference the real
directories captured above]

## Complexity Tracking

> **Fill ONLY if Constitution Check has violations that must be justified**

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| [e.g., 4th project] | [current need] | [why 3 projects insufficient] |
| [e.g., Repository pattern] | [specific problem] | [why direct DB access insufficient] |
