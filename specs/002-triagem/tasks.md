# Tasks: Triagem — filtro heurístico e enriquecimento

**Input**: Documentos de design de `/specs/002-triagem/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/cli.md, quickstart.md

**Tests**: incluídas — mesma decisão de `001-coleta-github` (TDD deliberado,
`.claude/skills/tdd-workflow`, `.claude/rules/python/testing.md`).

**Organization**: tarefas agrupadas por user story (spec.md) para implementação e teste
independentes.

## Path Conventions

Single project (plan.md, Structure Decision): `src/radar/`, `tests/{unit,integration,contract}/`
na raiz do repositório — mesma estrutura de `001-coleta-github`, sem diretórios novos.

---

## Phase 1: Setup

**Purpose**: confirmar que a base deixada por `001-coleta-github` cobre esta feature

- [X] T001 Confirmar que `pyproject.toml` já cobre as dependências desta feature (`requests`,
      `pytest`, `responses` — nenhuma nova) e que `src/radar/`, `tests/{unit,integration,contract}/`
      já existem (criados em `001-coleta-github`)

**Checkpoint**: nenhuma dependência nova a instalar; estrutura de diretórios pronta.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: infraestrutura que as três histórias de usuário compartilham

**⚠️ CRITICAL**: nenhuma user story começa antes desta fase estar completa

- [X] T002 [P] Estender `src/radar/store.py`: schema `screening_results` e `enriched_content`
      (`data-model.md`); funções `save_screening_result(repo_id, status, reason, pushed_at_snapshot,
      archived_snapshot, license_snapshot)`, `get_screening_result(repo_id)`,
      `save_enriched_content(repo_id, readme, license, manifest_filename, manifest)`,
      `get_enriched_content(repo_id)` — todas sobrescrevem por `repo_id` (chave primária, mesmo
      padrão de `upsert_repo`)
- [X] T003 [P] Estender `src/radar/github.py`: `get_repo(owner, name)` (`GET /repos/{owner}/{repo}`,
      via `get_json` — agora com `ETag` funcional, research.md §5), `get_root_contents(owner, name)`
      (`GET /repos/{owner}/{repo}/contents`, research.md §1), `compare_commits(owner, repo, base,
      head)` (`GET /repos/{owner}/{repo}/compare/{basehead}`, research.md §2) e
      `fetch_raw(download_url)` (GET direto a `raw.githubusercontent.com`, tratamento defensivo de
      erro sem assumir ausência de rate limit, research.md §4) — arquivo diferente de T002

**Checkpoint**: persistência e cliente HTTP prontos para as três user stories.

---

## Phase 3: User Story 1 - Filtro heurístico descarta candidatos óbvios (Priority: P1) 🎯 MVP

**Goal**: aplicar os cinco critérios de descarte a repositórios já coletados, registrando motivo,
sem nenhuma chamada de LLM.

**Independent Test**: `python -m radar.triage --capability audio` sobre uma base com pelo menos um
caso de cada critério — cada repositório recebe o resultado esperado (quickstart.md, Cenário 1).

### Tests for User Story 1

> Escrever estes testes primeiro; confirmar que falham antes de implementar.

- [X] T004 [P] [US1] Unit tests dos critérios só-de-metadados (arquivado, sem atividade >12 meses,
      licença bloqueada — research.md §3) em `tests/unit/test_filters.py`. Os critérios de fork
      (T008) e README ausente (T009), que exigem chamada de rede mockada, são cobertos em T006
      (integration) em vez de aqui — divisão por custo de chamada, não por completude de teste
- [X] T005 [P] [US1] Contract test — resumo do CLI no formato de `contracts/cli.md` em
      `tests/contract/test_triage_single_capability.py`
- [X] T006 [P] [US1] Integration test — Cenário 1 de `quickstart.md` em
      `tests/integration/test_triage_single_capability.py`

### Implementation for User Story 1

- [X] T007 [US1] Implementar `src/radar/filters.py`: critérios só-de-metadados (arquivado, sem push
      há mais de 12 meses, licença na lista bloqueada de research.md §3) como função pura sobre o
      que já está em `repos` — sem chamada de rede (FR-002, FR-003, FR-004)
- [X] T008 [US1] Estender `src/radar/filters.py`: critério de fork sem contribuição própria, usando
      `github.get_repo` (checar `fork`/`parent`) + `github.compare_commits` (`ahead_by == 0` →
      descarta; falha da chamada → não descarta, spec.md Edge Cases) (FR-006) — depende de T003,
      T007
- [X] T009 [US1] Estender `src/radar/filters.py`: critério de README ausente via
      `github.get_root_contents` (nenhuma entrada cujo nome comece com `readme`, case-insensitive)
      (FR-005); função `screen_repository()` final combina os cinco critérios em ordem
      barato→caro e retorna status + motivo (FR-007) **e também a listagem de `get_root_contents`
      obtida durante a checagem de README**, quando a execução chegou a buscá-la — para
      `enrich.py` (T013) reaproveitar em vez de buscar de novo (research.md §1, evita chamada
      duplicada à Contents API) — depende de T003, T008
- [X] T010 [US1] Implementar `src/radar/triage.py`: CLI (`--capability`, `--db`), consulta
      repositórios já coletados (join `repos`/`repo_capabilities`, reaproveita padrão de
      `collect.py`), chama `filters.screen_repository()` para cada um, persiste via
      `store.save_screening_result` (T002), imprime resumo (`contracts/cli.md`) — depende de T002,
      T009

**Checkpoint**: User Story 1 funcional e testável isoladamente.

---

## Phase 4: User Story 2 - Enriquecimento dos sobreviventes (Priority: P2)

**Goal**: baixar README, LICENSE e manifesto de todo repositório sobrevivente, sem clonar.

**Independent Test**: rodar o enriquecimento sobre um sobrevivente conhecido e confirmar conteúdo
disponível, com ausência de arquivo tratada sem erro (quickstart.md, Cenário 2).

### Tests for User Story 2

- [X] T011 [P] [US2] Unit tests das regras de seleção/desempate de README, LICENSE e manifesto
      (research.md §1) em `tests/unit/test_enrich.py`
- [X] T012 [P] [US2] Integration test — Cenário 2 de `quickstart.md` em
      `tests/integration/test_triage_enrichment.py`

### Implementation for User Story 2

- [X] T013 [US2] Implementar `src/radar/enrich.py`: selecionar, a partir da listagem de contents
      recebida como parâmetro (a mesma devolvida por `filters.screen_repository()` em T009, via
      `triage.py` — **nunca buscada de novo**), qual entrada representa README, LICENSE e
      manifesto (`pyproject.toml`/`package.json`), aplicando as regras de desempate de research.md
      §1 — depende de T003, T009
- [X] T014 [US2] Estender `src/radar/enrich.py`: baixar o conteúdo de cada arquivo selecionado via
      `github.fetch_raw(download_url)`; registrar ausência (LICENSE/manifesto) como estado
      explícito, não erro (FR-009) — depende de T013
- [X] T015 [US2] Integrar `src/radar/triage.py`: para todo repositório com
      `screening_results.status = 'sobrevivente'`, chamar `enrich.py` e persistir via
      `store.save_enriched_content` (T002), capturando falha de rede por repositório sem
      interromper os demais (FR-014) — o repositório afetado não conta nem como sobrevivente
      enriquecido nem como descartado, entra numa contagem separada; **estender o resumo impresso
      (T010) para incluir o segmento `X pendentes por erro de rede` quando essa contagem for > 0**,
      conforme `contracts/cli.md` — depende de T010 (US1), T002, T014

**Checkpoint**: User Stories 1 e 2 funcionam, isoladas e em conjunto.

---

## Phase 5: User Story 3 - Reexecução não repete trabalho já feito (Priority: P3)

**Goal**: reexecutar a triagem sem refazer download de conteúdo já obtido para repositórios sem
mudança de metadados, e reavaliar do zero os que mudaram.

**Independent Test**: rodar a triagem duas vezes seguidas — segunda execução não gera novo
download para repositórios inalterados; repositório com `pushed_at` atualizado é reavaliado
(quickstart.md, Cenário 3).

### Tests for User Story 3

- [X] T016 [P] [US3] Integration test — Cenário 3 de `quickstart.md` (reaproveitamento e
      reavaliação) em `tests/integration/test_triage_reexecution.py`

### Implementation for User Story 3

- [X] T017 [US3] Implementar em `src/radar/triage.py`: antes de chamar `filters.screen_repository()`
      para um repositório, comparar `pushed_at`/`archived`/`license_spdx` atuais (de `repos`)
      contra `screening_results.*_snapshot` salvo; se idênticos, reaproveitar o resultado existente
      sem nova chamada de rede (FR-012) — depende de T010, T015
- [X] T018 [US3] Implementar em `src/radar/triage.py`: se o snapshot mudou, reavaliar o repositório
      do zero contra todos os critérios de `filters.py` e, se ainda sobrevivente, rechamar
      `enrich.py` (FR-013) — depende de T017, mesmo arquivo

**Checkpoint**: as três histórias funcionam, incluindo reexecução idempotente.

---

## Phase 6: Polish & Cross-Cutting Concerns

- [X] T019 Validar por inspeção de código o Cenário 5 de `quickstart.md` (FR-014: falha de rede
      isolada não interrompe o laço; repositório afetado fica sem `enriched_content` e sem
      `screening_results` de descarte — pendente, não descartado). Registrar também que FR-001
      (filtro antes de qualquer chamada de LLM) é satisfeito por escopo — nenhum módulo desta
      feature importa ou chama biblioteca de LLM; a ordem "barato antes do caro" é estrutural, não
      precisa de tarefa dedicada
- [X] T020 [P] Atualizar `CLAUDE.md` §7 com as tabelas `screening_results` e `enriched_content`
      (nota já deixada em `data-model.md` — mesma pendência explícita que `001` resolveu em T027)
- [X] T021 Rodar `pytest --cov` e revisar cobertura conforme `.claude/rules/python/testing.md`
- [X] T022 [P] Rodar `ruff check src tests` e corrigir violações

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Fase 1)**: sem dependências.
- **Foundational (Fase 2)**: depende de Setup — bloqueia todas as user stories.
- **User Story 1 (Fase 3)**: depende de Foundational. Sem dependência de outra story.
- **User Story 2 (Fase 4)**: depende de Foundational **e** de `screening_results` existir para um
  repositório (T010, US1) antes de decidir o que enriquecer — não é independente de código, mas é
  independentemente testável (Independent Test não depende de US3).
- **User Story 3 (Fase 5)**: depende de Foundational; estende `triage.py` de US1 (T010) e US2
  (T015). Independentemente testável.
- **Polish (Fase 6)**: depende de todas as user stories desejadas estarem completas.

### Parallel Opportunities

- T002, T003 (Foundational) — arquivos diferentes, sem dependência entre si.
- T004, T005, T006 (testes de US1) — arquivos diferentes.
- T011, T012 (testes de US2) — arquivos diferentes.
- T020, T022 (Polish) — arquivos diferentes de T019/T021.

---

## Parallel Example: Foundational

```bash
# T002, T003 podem ser feitas em paralelo — arquivos distintos:
Task: "Estender src/radar/store.py com screening_results e enriched_content"
Task: "Estender src/radar/github.py com get_repo, get_root_contents, compare_commits, fetch_raw"
```

## Parallel Example: User Story 1

```bash
# Testes de US1 em paralelo:
Task: "Unit tests dos critérios só-de-metadados em tests/unit/test_filters.py"
Task: "Contract test em tests/contract/test_triage_single_capability.py"
Task: "Integration test em tests/integration/test_triage_single_capability.py"
```

---

## Implementation Strategy

### MVP primeiro (User Story 1 apenas)

1. Fase 1: Setup
2. Fase 2: Foundational (crítico — bloqueia tudo)
3. Fase 3: User Story 1
4. **Parar e validar**: `python -m radar.triage --capability audio` descarta e sobrevive
   corretamente (quickstart.md, Cenário 1)

Isso já entrega o valor central da fatia (cortar o óbvio antes do LLM) — mas sem enriquecimento
(US2), a classificação da feature `003-avaliacao` ainda não tem README/LICENSE/manifesto para ler.

### Entrega incremental

1. Setup + Foundational → base pronta
2. User Story 1 → validar isoladamente (filtro funcional)
3. User Story 2 → validar isoladamente (conteúdo disponível para a próxima feature)
4. User Story 3 → validar isoladamente (uso recorrente sem desperdício)
5. Polish

Recomendação: mantenedor único, seguir sequencial — mas aproveitar as tarefas `[P]` dentro de cada
fase.

---

## Notes

- `[P]` = arquivos diferentes, sem dependência entre as tarefas.
- `[US1]`/`[US2]`/`[US3]` mapeiam para as user stories de `spec.md`.
- Escrever os testes antes da implementação da fase correspondente; confirmar que falham primeiro.
- T020 (atualizar `CLAUDE.md` §7) só depois de T018 confirmar que o schema de `data-model.md` está
  correto na prática — mesma ordem que `001-coleta-github` seguiu (constituição, Princípio I).
