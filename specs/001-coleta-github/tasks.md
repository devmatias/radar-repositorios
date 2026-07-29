# Tasks: Coleta via API do GitHub

**Input**: Documentos de design de `/specs/001-coleta-github/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/cli.md, quickstart.md

**Tests**: incluídas. O projeto adotou TDD deliberadamente (`.claude/skills/tdd-workflow`,
`.claude/rules/python/testing.md` — pytest) e `plan.md` já define `tests/{unit,integration,contract}`
na estrutura de código; omitir tarefas de teste deixaria a estrutura do plano pela metade.

**Organization**: tarefas agrupadas por user story (spec.md) para implementação e teste
independentes.

## Path Conventions

Single project (plan.md, Structure Decision): `src/radar/`, `tests/{unit,integration,contract}/`
na raiz do repositório.

---

## Phase 1: Setup

**Purpose**: inicialização do projeto

- [X] T001 Criar a estrutura de diretórios `src/radar/`, `tests/unit/`, `tests/integration/`,
      `tests/contract/` conforme `plan.md`
- [X] T002 Inicializar `pyproject.toml` com dependência `requests` (research.md §1) e dependência
      de desenvolvimento `pytest`; criar `.env.example` com `GITHUB_TOKEN=` (constituição,
      Princípio IV — nunca versionar o valor real)
- [X] T003 [P] Configurar lint/formatação compatível com PEP 8 (`.claude/rules/python/coding-style.md`)

**Checkpoint**: projeto instalável, `pytest` roda (mesmo sem testes ainda).

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: infraestrutura que as três histórias de usuário compartilham

**⚠️ CRITICAL**: nenhuma user story começa antes desta fase estar completa

- [X] T004 [P] Criar `src/radar/capabilities.py` com o mapa das 12 capacidades e seus termos de
      busca, fonte única `CLAUDE.md` §2 (nunca duplicar a lista solta em outro arquivo)
- [X] T005 [P] Criar `src/radar/store.py`: schema SQLite (`repos`, `repo_capabilities`,
      `collection_runs` — `data-model.md`); função de upsert idempotente de `repos` por
      `(owner, name)`, sempre definindo `collected_at` no momento da escrita (FR-003, FR-005);
      função `link_repo_capability(repo_id, capability_slug)` que insere em
      `repo_capabilities` de forma idempotente pela chave composta (FR-004)
- [X] T006 [P] Criar `src/radar/github.py`: sessão `requests` autenticada via `GITHUB_TOKEN`;
      falhar imediatamente se a variável não estiver definida (FR-012) — antes de qualquer
      requisição de rede

**Checkpoint**: cliente autenticado, schema criado, mapa de capacidades disponível — pronto para
as user stories.

---

## Phase 3: User Story 1 - Descobrir candidatos para uma capacidade (Priority: P1) 🎯 MVP

**Goal**: rodar a coleta para uma única capacidade e obter candidatos persistidos com metadados e
data de coleta.

**Independent Test**: `python -m radar.collect --capability audio` — comparar resultado com busca
manual equivalente em github.com (quickstart.md, Cenário 1).

### Tests for User Story 1

> Escrever estes testes primeiro; confirmar que falham antes de implementar.

- [X] T007 [P] [US1] Contract test — invocação `--capability <slug>` produz linha de resumo no
      formato de `contracts/cli.md` em `tests/contract/test_collect_single_capability.py`
- [X] T008 [P] [US1] Integration test — Cenário 1 de `quickstart.md` em
      `tests/integration/test_collect_single_capability.py`

### Implementation for User Story 1

- [X] T009 [US1] Implementar busca de uma capacidade em `src/radar/github.py`
      (`search_repositories`): Search API por termo de texto e por `topic:`, exclusivamente via
      API oficial (FR-001, FR-006); mapear os campos da resposta (`stargazers_count`,
      `forks_count`, `license.spdx_id`, `language`, `archived`, `pushed_at`, etc.) para o schema
      de `repos` em `data-model.md` (FR-002)
- [X] T010 [US1] Implementar orquestração de uma capacidade em `src/radar/discovery.py`, usando
      `capabilities.py` (T004) e `github.py` (T009); para cada repositório encontrado, chamar o
      upsert de `repos` e `link_repo_capability` (T005) associando-o à capacidade buscada
      (FR-004) — depende de T009, T005
- [X] T011 [P] [US1] Implementar escrita de `collection_runs` (status `ok`/`falhou`,
      `candidates_found`, `error_message`) em `src/radar/store.py` — depende de T005, arquivo
      diferente de T009/T010
- [X] T012 [US1] Implementar `src/radar/collect.py`: argumento `--capability` (execução isolada
      de uma capacidade, FR-010), validação de slug contra `capabilities.py`, chamada a
      `discovery.py`, impressão do resumo — depende de T010, T011
- [X] T013 [US1] Tratar falha de busca de uma capacidade (rede, erro de API) como
      `status='falhou'` com mensagem, sem interromper o processo (FR-009 aplicado à capacidade
      isolada) em `src/radar/discovery.py`

**Checkpoint**: User Story 1 funcional e testável isoladamente.

---

## Phase 4: User Story 2 - Coletar as 12 capacidades numa única execução (Priority: P1)

**Goal**: rodar a coleta completa e obter candidatos para as 12 capacidades numa única execução.

**Independent Test**: `python -m radar.collect` sem argumento — confirmar que as 12 capacidades
aparecem no resumo (quickstart.md, Cenário 2).

### Tests for User Story 2

- [X] T014 [P] [US2] Contract test — CLI sem `--capability` cobre as 12 capacidades em
      `tests/contract/test_collect_all_capabilities.py`
- [X] T015 [P] [US2] Integration test — Cenário 2 de `quickstart.md` em
      `tests/integration/test_collect_all_capabilities.py`

### Implementation for User Story 2

- [X] T016 [US2] Estender `src/radar/collect.py`: sem `--capability`, iterar as 12 capacidades de
      `capabilities.py` (execução completa, FR-010), chamando `discovery.py` (T010) para cada
      uma — depende de T010, T012
- [X] T017 [US2] Garantir que falha numa capacidade não interrompe as demais (laço com tratamento
      de exceção por capacidade, reaproveitando T013) em `src/radar/collect.py` (FR-009 no nível
      da execução completa)
- [X] T018 [US2] Consolidar o resumo final agregando as 12 linhas no formato de `contracts/cli.md`
      (FR-011) em `src/radar/collect.py`

**Checkpoint**: User Stories 1 e 2 funcionam, isoladas e em conjunto.

---

## Phase 5: User Story 3 - Repetir sem duplicar nem estourar o limite da API (Priority: P2)

**Goal**: re-executar a coleta sem duplicar repositórios e sem falhar por rate limit.

**Independent Test**: rodar a mesma capacidade duas vezes seguidas — zero duplicatas; rate limit
tratado sem abortar (quickstart.md, Cenários 3, 4 e 5).

### Tests for User Story 3

- [X] T019 [P] [US3] Contract test — duas execuções seguidas não duplicam registros em
      `tests/contract/test_collect_idempotent.py`
- [X] T020 [P] [US3] Integration test — Cenários 3 (idempotência) e 4 (token ausente) de
      `quickstart.md` em `tests/integration/test_collect_reexecution.py`

### Implementation for User Story 3

- [X] T021 [US3] Implementar tratamento do limite primário em `src/radar/github.py`: ao
      `x-ratelimit-remaining == 0`, dormir até o instante exato de `x-ratelimit-reset`, emitindo
      mensagem em stderr no início e no fim da pausa (research.md §2, Clarifications, FR-007)
- [X] T022 [US3] Implementar tratamento do limite secundário em `src/radar/github.py`:
      `retry-after` se presente, senão ≥60s; backoff exponencial com teto de tentativas apenas se
      a falha persistir (research.md §2) — depende de T021, mesmo arquivo
- [X] T023 [US3] Implementar cache condicional (`ETag`/`If-None-Match`) em `src/radar/github.py`
      (research.md §3, FR-008) — depende de T022, mesmo arquivo
- [X] T024 [P] [US3] Reforçar upsert idempotente em `src/radar/store.py`: repositório já existente
      é atualizado, nunca duplicado, sob reexecução real (FR-005) — depende de T005/T011, arquivo
      diferente de T021-T023
- [X] T025 [P] [US3] Implementar a checagem de `GITHUB_TOKEN` como primeira instrução de
      `src/radar/collect.py`, antes de qualquer chamada de rede (FR-012) — arquivo diferente de
      T021-T023

**Checkpoint**: as três histórias funcionam, incluindo reexecução idempotente e resiliente a
rate limit.

---

## Phase 6: Polish & Cross-Cutting Concerns

- [X] T026 Validar por inspeção de código o Cenário 5 de `quickstart.md` (mensagens de pausa e
      tempo de espera correspondendo a `x-ratelimit-reset`, não a uma sequência de backoff)
- [X] T027 [P] Atualizar `CLAUDE.md` §7 com as tabelas `repo_capabilities` e `collection_runs`
      (nota já deixada em `data-model.md` — pendência explícita desde o plano)
- [X] T028 Rodar `pytest --cov` e revisar cobertura conforme `.claude/rules/python/testing.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Fase 1)**: sem dependências.
- **Foundational (Fase 2)**: depende de Setup — bloqueia todas as user stories.
- **User Story 1 (Fase 3)**: depende de Foundational. Sem dependência de outra story.
- **User Story 2 (Fase 4)**: depende de Foundational **e** reaproveita T010/T012/T013 de US1
  (a orquestração de uma capacidade é a base do laço sobre as 12) — não é independente de código,
  mas é independentemente testável (Independent Test não depende de US3 estar pronta).
- **User Story 3 (Fase 5)**: depende de Foundational; estende `github.py` (T009) e `store.py`
  (T005/T011) de US1. Independentemente testável.
- **Polish (Fase 6)**: depende de todas as user stories desejadas estarem completas.

### Parallel Opportunities

- T004, T005, T006 (Foundational) — arquivos diferentes, sem dependência entre si.
- T007, T008 (testes de US1) — arquivos diferentes.
- T011 pode rodar em paralelo com T009/T010 (arquivo diferente, schema já definido em
  `data-model.md` não exige que `github.py`/`discovery.py` existam primeiro).
- T014, T015 (testes de US2) — arquivos diferentes.
- T019, T020 (testes de US3) — arquivos diferentes.
- T024, T025 — arquivos diferentes de T021-T023 (que são sequenciais entre si, mesmo arquivo
  `github.py`).

---

## Parallel Example: Foundational

```bash
# T004, T005, T006 podem ser feitas em paralelo — arquivos distintos, sem dependência:
Task: "Criar src/radar/capabilities.py com o mapa de 12 capacidades"
Task: "Criar src/radar/store.py com schema e upsert idempotente"
Task: "Criar src/radar/github.py com sessão autenticada e fail-fast (FR-012)"
```

## Parallel Example: User Story 1

```bash
# Testes de US1 em paralelo:
Task: "Contract test em tests/contract/test_collect_single_capability.py"
Task: "Integration test em tests/integration/test_collect_single_capability.py"
```

---

## Implementation Strategy

### MVP primeiro (User Story 1 apenas)

1. Fase 1: Setup
2. Fase 2: Foundational (crítico — bloqueia tudo)
3. Fase 3: User Story 1
4. **Parar e validar**: `python -m radar.collect --capability audio` funciona ponta a ponta
   (quickstart.md, Cenário 1)

Isso já satisfaz o critério de pronto de `CLAUDE.md` §9 para uma capacidade — mas não para as 12,
que exige User Story 2.

### Entrega incremental

1. Setup + Foundational → base pronta
2. User Story 1 → validar isoladamente (MVP de uma capacidade)
3. User Story 2 → validar isoladamente (as 12 capacidades — necessário para `CLAUDE.md` §9)
4. User Story 3 → validar isoladamente (uso recorrente sustentável)
5. Polish

Recomendação: como mantenedor único, seguir sequencial (não há equipe para paralelizar user
stories) — mas dentro de cada fase, aproveitar as tarefas `[P]` para não bloquear em ordem
arbitrária.

---

## Notes

- `[P]` = arquivos diferentes, sem dependência entre as tarefas.
- `[US1]`/`[US2]`/`[US3]` mapeiam para as user stories de `spec.md`.
- Escrever os testes antes da implementação da fase correspondente; confirmar que falham primeiro.
- T027 (atualizar `CLAUDE.md` §7) só depois de T024 confirmar que o schema de `data-model.md` está
  correto na prática — não antes (constituição, Princípio I: não afirmar o que ainda não foi
  verificado).
