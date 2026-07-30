# Tasks: Curadoria — deduplicação, fichas e radar consolidado

**Input**: Documentos de design de `/specs/004-curadoria/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/cli.md, quickstart.md

**Tests**: incluídas — mesma decisão de `001`/`002`/`003` (TDD deliberado). Nenhuma chamada real de
LLM (esta feature não usa LLM, Constitution Check); `get_repo` é sempre mockado via `responses`.

**Organization**: tarefas agrupadas por user story (spec.md) para implementação e teste
independentes.

## Path Conventions

Single project (plan.md, Structure Decision): `src/radar/`, `tests/{unit,integration,contract}/`
na raiz do repositório — mesma estrutura das features anteriores.

---

## Phase 1: Setup

- [X] T001 Confirmar que nenhuma dependência nova é necessária (reaproveita `requests`, `pytest`,
      `responses`); confirmar que `docs/repos/` não precisa existir previamente — criado sob
      demanda na primeira escrita

**Checkpoint**: nenhuma dependência nova; nada a instalar.

---

## Phase 2: Foundational (Blocking Prerequisites)

**⚠️ CRITICAL**: nenhuma user story começa antes desta fase estar completa

- [X] T002 [P] Estender `src/radar/store.py`: dataclass `PublicationRepo` (data-model.md);
      `get_current_evaluations(conn)` — avaliação vigente (maior `evaluated_at`) por par
      `(repo_id, capability_slug)`, para **todos** os pares, não um específico (distinto de
      `get_latest_evaluation` de `003-avaliacao`); `get_repo_for_publication(conn, repo_id)` —
      campos de `repos` para ficha e desempate de dedup, incluindo `collected_at`
- [X] T003 [P] Criar `src/radar/dedupe.py`: função para agrupar repositórios por relação de fork
      confirmada via `github.get_repo` (research.md §1-2) — recebe a lista de repositórios em
      escopo e o `GitHubClient`, devolve `ForkGroup`s (data-model.md); falha isolada ao consultar
      um repositório específico não interrompe o agrupamento dos demais (trata como "sem relação
      confirmável", nunca deduplica por suposição) — arquivo diferente de T002

**Checkpoint**: consultas de avaliação vigente e agrupamento de forks prontos para as quatro user
stories.

---

## Phase 3: User Story 1 - Deduplicação de forks confirmados (Priority: P1) 🎯 MVP

**Goal**: consolidar pares de forks confirmados, mantendo o de maior sinal, antes de publicar.

**Independent Test**: `python -m radar.curate --capability audio` sobre duas avaliações de um par
fork confirmado — só a de maior sinal vira ficha (quickstart.md, Cenário 1).

### Tests for User Story 1

- [X] T004 [P] [US1] Unit tests do agrupamento de forks em `dedupe.py`: par confirmado por
      `parent.full_name`, critério de desempate (estrelas → `pushed_at` → `id`), e ausência de
      relação (não agrupa) em `tests/unit/test_dedupe.py`
- [X] T005 [P] [US1] Integration test — Cenário 1 de `quickstart.md` em
      `tests/integration/test_curate_dedup.py`

### Implementation for User Story 1

- [X] T006 [US1] Implementar em `src/radar/dedupe.py`: `group_confirmed_forks(client, repos) ->
      list[ForkGroup]` — chama `get_repo` uma vez por repositório (research.md §2), agrupa por
      `parent.full_name`, aplica o desempate de sinal (FR-002) — depende de T003
- [X] T007 [US1] Implementar `src/radar/curate.py`: CLI base (`--capability`, `--db`,
      `--docs-dir`); consulta **todas** as avaliações vigentes (`get_current_evaluations`, T002,
      sem filtrar por `--capability` ainda — relação de fork é propriedade do repositório, não da
      capacidade, então o agrupamento precisa do universo completo para não perder um par cujos
      dois lados foram avaliados em capacidades diferentes), agrupa por
      `dedupe.group_confirmed_forks` (T006) sobre esse universo completo, determina o conjunto de
      pares repositório+capacidade pós-dedup (excluindo "perdedores" de cada `ForkGroup`, FR-002);
      **só então** filtra por `--capability` (quando fornecido) para decidir quais pares desse
      conjunto pós-dedup geram ficha nesta execução — depende de T002, T006

**Checkpoint**: User Story 1 funcional e testável isoladamente.

---

## Phase 4: User Story 2 - Geração de fichas individuais (Priority: P1)

**Goal**: gerar `docs/repos/<owner>__<name>.md` por par repositório+capacidade sobrevivente.

**Independent Test**: avaliação "adotar" com notas completas e avaliação sem notas opcionais —
ambas geram ficha válida (quickstart.md, Cenário 2).

### Tests for User Story 2

- [X] T008 [P] [US2] Unit tests da formatação da ficha em `report.py`: cabeçalho com os 6 campos
      fixos, corpo com as 5 seções, e o caso de `tech_notes`/`business_notes` ausentes (só
      `reason`) em `tests/unit/test_report.py`
- [X] T009 [P] [US2] Integration test — Cenário 2 de `quickstart.md` em
      `tests/integration/test_curate_fichas.py`

### Implementation for User Story 2

- [X] T010 [US2] Implementar `src/radar/report.py`: `render_ficha(publication_repo, evaluation,
      capability_slug) -> str` — cabeçalho fixo (repositório, URL, capacidade, decisão, licença,
      última coleta, FR-005) e corpo (o que faz/como integra/custo de operação/bloqueios e
      alertas/veredito, FR-006) a partir de `tech_notes`/`business_notes`/`blockers`/`reason`
- [X] T011 [US2] Integrar `src/radar/curate.py`: para cada par sobrevivente (T007), chamar
      `report.render_ficha` (T010) e escrever em `docs/repos/<owner>__<name>.md` (com sufixo de
      capacidade quando o repositório tiver mais de uma avaliação vigente, FR-009) — depende de
      T007, T010

**Checkpoint**: User Stories 1 e 2 funcionam, isoladas e em conjunto — já satisfaz o valor central
da feature.

---

## Phase 5: User Story 3 - Radar consolidado (Priority: P2)

**Goal**: atualizar `docs/radar.md` agrupando por capacidade os repositórios `adotar` vigentes.

**Independent Test**: três avaliações `adotar` em capacidades diferentes e uma `rejeitar` — o
radar lista as três, omite a rejeitada (quickstart.md, Cenário 3).

### Tests for User Story 3

- [X] T012 [P] [US3] Integration test — Cenário 3 de `quickstart.md` em
      `tests/integration/test_curate_radar.py`, incluindo a segunda parte (reavaliação
      `adotar` → `rejeitar` remove o repositório na próxima execução — achado U1 do
      `/speckit-analyze`, spec.md US3 Acceptance Scenario 2)

### Implementation for User Story 3

- [X] T013 [US3] Implementar `src/radar/report.py`: `render_radar(adopted_by_capability) -> str` —
      agrupa por capacidade os repositórios com `decision = 'adotar'` vigente (FR-007)
- [X] T014 [US3] Integrar `src/radar/curate.py`: reunir os `adotar` vigentes entre **todas** as
      capacidades — usando o conjunto pós-dedup já calculado sobre o universo completo em T007
      (nunca uma consulta independente a `get_current_evaluations`, e nunca filtrado pelo
      `--capability` desta execução, `contracts/cli.md`) — um repositório "perdedor" de
      `ForkGroup` (T006) não aparece no radar mesmo que sua decisão seja `adotar`, exatamente como
      não recebe ficha própria (achado I1 do `/speckit-analyze`, mantém os dois artefatos de
      publicação consistentes entre si); chamar `report.render_radar` (T013) e sobrescrever
      `docs/radar.md` por inteiro (FR-008) — depende de T002, T007, T013

**Checkpoint**: as três primeiras histórias funcionam, incluindo o radar consolidado.

---

## Phase 6: User Story 4 - Sinalização de duplicidade não verificável (Priority: P3)

**Goal**: sinalizar (nunca mesclar) repositórios com nome muito parecido sem fork confirmado.

**Independent Test**: dois repositórios com nome normalizado igual, owners diferentes, sem fork
confirmado — ambos ganham ficha com nota cruzada (quickstart.md, Cenário 4).

### Tests for User Story 4

- [X] T015 [P] [US4] Unit tests da normalização/comparação de nome em `dedupe.py`:
      `speech-kit`/`Speech_Kit` batem, nomes diferentes não batem, em `tests/unit/test_dedupe.py`
- [X] T016 [P] [US4] Integration test — Cenário 4 de `quickstart.md` em
      `tests/integration/test_curate_suspected_duplicates.py`

### Implementation for User Story 4

- [X] T017 [US4] Implementar em `src/radar/dedupe.py`: `flag_suspected_duplicates(repos,
      confirmed_groups) -> dict[int, list[int]]` — normaliza nome (minúsculo, sem `-`/`_`/`.`),
      compara só entre repositórios **fora** de qualquer `ForkGroup` confirmado (research.md §3),
      nunca consome API nova (FR-003) — depende de T006 (para saber quem já está agrupado)
- [X] T018 [US4] Integrar `src/radar/curate.py`/`report.py`: quando um repositório tem
      duplicata suspeita (T017), incluir na ficha uma nota citando o(s) outro(s) repositório(s);
      **acumular as 5 contagens exigidas por `contracts/cli.md`** (fichas publicadas, pares
      consolidados por dedup, repositórios sinalizados como duplicata suspeita, repositórios
      adotados no radar, capacidades presentes no radar) e imprimir o resumo de duas linhas ao
      final de `main()` — achado C1 do `/speckit-analyze`, mesmo padrão de lacuna já corrigido em
      `002`/`003` — depende de T007, T011, T014, T017

**Checkpoint**: as quatro user stories funcionam, incluindo a sinalização de duplicidade.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [X] T019 Integration test — Cenário 5 de `quickstart.md` (idempotência: duas execuções seguidas
      produzem o mesmo conteúdo de arquivo, FR-008) em `tests/integration/test_curate_idempotent.py`;
      **incluir asserção de que `evaluations` tem o mesmo conteúdo antes e depois da execução**
      (FR-010, achado C2 do `/speckit-analyze` — nenhuma tarefa verificava isso explicitamente)
- [X] T020 Integration test — Cenário 6 de `quickstart.md` (falha isolada de `get_repo` não
      interrompe a publicação dos demais, trata como sem relação confirmável) em
      `tests/integration/test_curate_fork_check_failure.py`
- [X] T021 [P] Atualizar `CLAUDE.md` §7: anotar que `docs/repos/*.md` e `docs/radar.md` são
      gerados por `004-curadoria` (a árvore já previa os caminhos, sem dizer qual feature os
      produz — data-model.md, "Nota para CLAUDE.md §7")
- [X] T022 Rodar `pytest --cov=src --cov-report=term-missing` e revisar cobertura
- [X] T023 [P] Rodar `ruff check src tests` e corrigir violações

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Fase 1)**: sem dependências.
- **Foundational (Fase 2)**: depende de Setup — bloqueia todas as user stories.
- **User Story 1 (Fase 3)**: depende de Foundational. Sem dependência de outra story.
- **User Story 2 (Fase 4)**: depende de Foundational **e** de US1 (T007) já decidir quais pares
  sobrevivem à dedup antes de gerar ficha — não é independente de código, mas é
  independentemente testável.
- **User Story 3 (Fase 5)**: depende de Foundational (T002); não depende de US1/US2 no código
  (radar consolidado agrega direto de `get_current_evaluations`), mas reaproveita `curate.py` de
  US1 como ponto de integração. Independentemente testável.
- **User Story 4 (Fase 6)**: depende de Foundational e de US1 (T006, para saber quem já está
  confirmado como fork) e US2 (T011, para anexar a nota na ficha). Independentemente testável.
- **Polish (Fase 7)**: depende de todas as user stories desejadas estarem completas.

### Parallel Opportunities

- T002, T003 (Foundational) — arquivos diferentes.
- T004, T005 (testes de US1) — arquivos diferentes.
- T008, T009 (testes de US2) — arquivos diferentes.
- T015, T016 (testes de US4) — arquivos diferentes.
- T021, T023 (Polish) — arquivos diferentes de T019/T020/T022.

---

## Parallel Example: Foundational

```bash
Task: "Estender src/radar/store.py com get_current_evaluations e get_repo_for_publication"
Task: "Criar src/radar/dedupe.py com o esqueleto de agrupamento por fork"
```

---

## Implementation Strategy

### MVP primeiro (User Stories 1 e 2)

1. Fase 1: Setup
2. Fase 2: Foundational (crítico — bloqueia tudo)
3. Fase 3: User Story 1 (dedup de forks confirmados)
4. Fase 4: User Story 2 (geração de fichas)
5. **Parar e validar**: `python -m radar.curate --capability audio` produz fichas corretas, sem
   duplicata de fork (quickstart.md, Cenários 1–2) — **MVP completo aqui**

### Entrega incremental

1. Setup + Foundational → base pronta
2. User Story 1 → validar isoladamente (dedup funcional)
3. User Story 2 → validar isoladamente (fichas geradas) — **MVP completo aqui**
4. User Story 3 → validar isoladamente (radar consolidado)
5. User Story 4 → validar isoladamente (sinalização de duplicidade)
6. Polish

---

## Notes

- `[P]` = arquivos diferentes, sem dependência entre as tarefas.
- `[US1]`/`[US2]`/`[US3]`/`[US4]` mapeiam para as user stories de `spec.md`.
- Escrever os testes antes da implementação da fase correspondente; confirmar que falham primeiro.
- Nenhuma chamada real de rede em teste — `get_repo` sempre mockado via `responses`, escrita de
  arquivo sempre em `tmp_path` (`--docs-dir`).
- T021 (atualizar `CLAUDE.md` §7) só depois de T014/T018 confirmarem que o formato de saída está
  correto na prática — mesma ordem que as features anteriores seguiram.
