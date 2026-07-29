# Tasks: Avaliação — classificação por LLM e rubrica

**Input**: Documentos de design de `/specs/003-avaliacao/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/cli.md, quickstart.md

**Tests**: incluídas — mesma decisão de `001`/`002` (TDD deliberado). Nenhum teste chama a API real
de LLM (quickstart.md, Pré-requisitos) — tudo mockado via monkeypatch do cliente `llm.py`.

**Organization**: tarefas agrupadas por user story (spec.md) para implementação e teste
independentes.

## Path Conventions

Single project (plan.md, Structure Decision): `src/radar/`, `tests/{unit,integration,contract}/`
na raiz do repositório — mesma estrutura de `001`/`002`.

## Nota de escopo (eixo zero da rubrica)

`score.py` (T012) implementa só os eixos técnico e de negócio — o eixo zero é decisão por
capacidade, fora do código desta feature. Ver `spec.md` FR-005 e Assumptions (correção aplicada
após `/speckit-analyze`, achado I1) — fonte única da justificativa, não repetida aqui.

---

## Phase 1: Setup

- [X] T001 Adicionar `google-genai` e `openai` a `pyproject.toml` (dependências novas,
      research.md §1/§2); adicionar `GEMINI_API_KEY=` e `OPENROUTER_API_KEY=` a `.env.example`
      com comentário sobre a distinção entre a chave de API (gratuita, `aistudio.google.com`) e
      qualquer assinatura paga do app Gemini (research.md §1) — nunca versionar valor real

**Checkpoint**: dependências declaradas; nenhuma instalada/testada ainda.

---

## Phase 2: Foundational (Blocking Prerequisites)

**⚠️ CRITICAL**: nenhuma user story começa antes desta fase estar completa

- [X] T002 [P] Estender `src/radar/store.py`: `CREATE TABLE IF NOT EXISTS evaluations` conforme
      `data-model.md` (append-only — `id` autoincremento, sem `UNIQUE (repo_id, capability_slug)`);
      `save_evaluation(repo_id, capability_slug, decision, reason, tech_notes, business_notes,
      blockers, pushed_at_snapshot, archived_snapshot, license_snapshot)` sempre insere linha nova,
      define `evaluated_at` e `expires_at` (só quando `decision == 'adotar'`, FR-008);
      `get_latest_evaluation(repo_id, capability_slug)` — última linha por `evaluated_at` (para o
      critério de pular reavaliação, FR-010); `get_calibration_context(capability_slug, limit)` —
      decisões/motivos de avaliações já registradas **para a capacidade, entre repositórios
      diferentes** (Princípio V — distinto de `get_latest_evaluation`, que é por repositório)
- [X] T003 [P] Criar `src/radar/llm.py`: cliente com cadeia de fallback — `gemini-3.5-flash-lite`/
      `gemini-3.5-flash` via `google-genai` como principal (research.md §1), `openai/gpt-oss-20b:free`
      via SDK `openai` apontado para `https://openrouter.ai/api/v1` como fallback (research.md §2);
      falha em qualquer chamada do principal (erro de cota ou do provedor) aciona o fallback
      automaticamente (FR-004); função para montar prompt com conteúdo de terceiros delimitado
      explicitamente e instrução de que o conteúdo é dado, nunca comando (research.md §3, Princípio
      VI); suporte a saída estruturada por schema para os dois provedores — arquivo diferente de T002

**Checkpoint**: persistência de avaliações e cliente de LLM com fallback prontos para as quatro
user stories.

---

## Phase 3: User Story 1 - Classificação em lote (Priority: P1) 🎯 MVP

**Goal**: classificar repositórios sobreviventes/enriquecidos em capacidades, em chamadas de lote.

**Independent Test**: `python -m radar.evaluate --capability audio` sobre sobreviventes conhecidos
— número de chamadas de LLM proporcional a lotes, não a repositórios (quickstart.md, Cenário 1).

### Tests for User Story 1

- [X] T004 [P] [US1] Unit test — o prompt de classificação delimita conteúdo de terceiros
      (`readme_text`/`license_text`/`manifest_text`) com marcador explícito e instrução de que é
      dado, não comando (research.md §3) em `tests/unit/test_classify.py`
- [X] T005 [P] [US1] Unit test — `llm.py` cai para o fallback quando a chamada principal falha
      (erro de cota simulado) em `tests/unit/test_llm_fallback.py`
- [X] T006 [P] [US1] Integration test — Cenário 1 de `quickstart.md` em
      `tests/integration/test_evaluate_classification.py`
- [X] T007 [P] [US1] Unit test — parsing da resposta estruturada de classificação em resultado
      por repositório (capacidade(s) + resumo), incluindo o caso de lista de capacidades vazia
      (achado C2 do `/speckit-analyze`) em `tests/unit/test_classify.py`

### Implementation for User Story 1

- [X] T008 [US1] Implementar `src/radar/classify.py`: monta prompt em lote a partir de
      repositórios sobreviventes (`screening_results.status = 'sobrevivente'`) e seu
      `enriched_content`, delimitando conteúdo de terceiros (T003); chama `llm.py` pedindo saída
      estruturada com capacidade(s) atribuída(s) + resumo (o que faz/como integra/requisitos) por
      repositório do lote (FR-001, FR-002, FR-003); **repositório cuja lista de capacidades vier
      vazia na resposta do LLM não gera avaliação nenhuma** (spec.md Edge Cases — não força
      encaixe) — depende de T003
- [X] T009 [US1] Implementar `src/radar/evaluate.py`: CLI (`--capability`, `--db`); consulta
      repositórios elegíveis (join `repos`/`screening_results`/`repo_capabilities`/
      `enriched_content`, filtrando `status = 'sobrevivente'`) **excluindo os que já têm avaliação
      vigente** (`get_latest_evaluation`, T002 — FR-010, verificado antes de montar qualquer
      lote, para não gastar nem classificação nem scoring à toa); **contar quantos foram excluídos
      por essa checagem e repassar essa contagem para T013 aparecer como `ja_avaliados` no resumo**
      (`contracts/cli.md`) — depende de T002, T008

**Checkpoint**: User Story 1 funcional e testável isoladamente.

---

## Phase 4: User Story 2 - Scoring com decisão justificada (Priority: P1)

**Goal**: aplicar a rubrica (eixo técnico + eixo de negócio) e produzir decisão justificada.

**Independent Test**: repositório com licença bloqueada → `rejeitar` citando o bloqueio;
repositório limpo → `adotar`/`observar` com justificativa (quickstart.md, Cenário 2).

### Tests for User Story 2

- [X] T010 [P] [US2] Unit test — repositório com `enriched_content.license_text`/`repos.license_spdx`
      bloqueado produz `decision = 'rejeitar'` com `blockers` citando a licença em
      `tests/unit/test_score.py`
- [X] T011 [P] [US2] Integration test — Cenário 2 de `quickstart.md` em
      `tests/integration/test_evaluate_scoring.py`

### Implementation for User Story 2

- [X] T012 [US2] Implementar `src/radar/score.py`: aplica eixo técnico e eixo de negócio
      (CLAUDE.md §3.1/§3.2) sobre a classificação de cada repositório (T008), via `llm.py` (T003),
      com saída estruturada `decision`/`reason`/`tech_notes`/`business_notes`/`blockers` (FR-005,
      FR-006, FR-007, FR-013) — depende de T003
- [X] T013 [US2] Integrar `src/radar/evaluate.py`: para cada repositório classificado, chamar
      `score.py` (T012) e persistir via `store.save_evaluation` (T002); imprimir resumo
      (`contracts/cli.md`) — depende de T009, T012, T002

**Checkpoint**: User Stories 1 e 2 funcionam, isoladas e em conjunto — já satisfaz o valor central
da feature.

---

## Phase 5: User Story 3 - Calibração por histórico (Priority: P2)

**Goal**: scoring de um novo candidato considera avaliações anteriores da mesma capacidade.

**Independent Test**: avaliação anterior registrada para a capacidade X aparece como contexto ao
pontuar um novo candidato da mesma capacidade (quickstart.md, Cenário 3).

### Tests for User Story 3

- [X] T014 [P] [US3] Integration test — Cenário 3 de `quickstart.md` (avaliação anterior aparece no
      prompt de scoring, verificável no corpo da chamada mockada) em
      `tests/integration/test_evaluate_calibration.py`

### Implementation for User Story 3

- [X] T015 [US3] Estender `src/radar/score.py`: incluir o contexto de calibração
      (`store.get_calibration_context`, T002) no prompt de scoring quando existir avaliação prévia
      para a capacidade (FR-009); ausência de histórico não é erro (primeira rodada) — depende de
      T012, T002. **Decisão de escopo** (achado U1 do `/speckit-analyze`): a consulta usa
      qualquer avaliação já persistida no momento da chamada, incluindo avaliações gravadas mais
      cedo na mesma execução (sem lógica de exclusão) — comportamento simples, e mais avaliações
      dentro do mesmo lote só tornam a calibração mais informada, não é considerado um problema

**Checkpoint**: as três primeiras histórias funcionam, incluindo calibração.

---

## Phase 6: User Story 4 - Resiliência a esgotamento de cota (Priority: P3)

**Goal**: classificação e scoring continuam funcionando com o modelo principal indisponível.

**Independent Test**: modelo principal falha (cota simulada) → sistema usa o fallback
automaticamente, sem interromper o lote (quickstart.md, Cenário 4).

### Tests for User Story 4

- [X] T016 [P] [US4] Integration test — Cenário 4 de `quickstart.md`, ponta a ponta via
      `evaluate.py` (T005 já cobre `llm.py` isoladamente; este cobre o fluxo completo) em
      `tests/integration/test_evaluate_fallback.py`

### Implementation for User Story 4

- [X] T017 [US4] Reforçar `src/radar/llm.py`: teto de tentativas antes de desistir e propagar erro
      quando **toda** a cadeia (principal + fallback) falha (research.md §2) — depende de T003,
      mesmo arquivo
- [X] T018 [US4] Tratar em `src/radar/evaluate.py`: lote cuja cadeia inteira falhou fica
      "pendente" no resumo (FR-012, `contracts/cli.md`), sem interromper os demais lotes — depende
      de T009, T017

**Checkpoint**: as quatro user stories funcionam, incluindo resiliência a falha de provedor.

---

## Phase 7: Polish & Cross-Cutting Concerns

- [X] T019 Integration test — Cenário 5 de `quickstart.md` (FR-010: segunda execução não gera
      chamada de LLM para repositórios com avaliação vigente; contam como `ja_avaliados` no
      resumo) em `tests/integration/test_evaluate_reexecution.py`
- [X] T020 Integration test — Cenário 6 de `quickstart.md` (Princípio VI: instrução embutida no
      README não altera a decisão) em `tests/integration/test_evaluate_prompt_injection.py`
- [X] T021 [P] Atualizar `CLAUDE.md` §7 com o schema final de `evaluations` (incluindo os três
      campos de snapshot novos — nota já deixada em `data-model.md`, mesmo padrão de `001`/`002`)
- [X] T022 Rodar `pytest --cov=src --cov-report=term-missing` e revisar cobertura
- [X] T023 [P] Rodar `ruff check src tests` e corrigir violações

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Fase 1)**: sem dependências.
- **Foundational (Fase 2)**: depende de Setup — bloqueia todas as user stories.
- **User Story 1 (Fase 3)**: depende de Foundational. Sem dependência de outra story.
- **User Story 2 (Fase 4)**: depende de Foundational **e** da classificação de US1 (T008/T009)
  já existir — não é independente de código, mas é independentemente testável.
- **User Story 3 (Fase 5)**: depende de Foundational e de US2 (T012) — estende o prompt de
  scoring. Independentemente testável.
- **User Story 4 (Fase 6)**: depende de Foundational; estende `llm.py` (T003) e `evaluate.py`
  (T009) de US1. Independentemente testável.
- **Polish (Fase 7)**: depende de todas as user stories desejadas estarem completas.

### Parallel Opportunities

- T002, T003 (Foundational) — arquivos diferentes.
- T004, T005, T006, T007 (testes de US1) — T004/T007 tocam o mesmo arquivo de teste mas são
  independentes entre si; T005/T006 são arquivos diferentes.
- T010, T011 (testes de US2) — arquivos diferentes.
- T021, T023 (Polish) — arquivos diferentes de T019/T020/T022.

---

## Parallel Example: Foundational

```bash
Task: "Estender src/radar/store.py com a tabela evaluations e as funções de leitura/escrita"
Task: "Criar src/radar/llm.py com cliente Gemini + fallback OpenRouter"
```

---

## Implementation Strategy

### MVP primeiro (User Stories 1 e 2)

1. Fase 1: Setup
2. Fase 2: Foundational (crítico — bloqueia tudo)
3. Fase 3: User Story 1 (classificação)
4. Fase 4: User Story 2 (scoring justificado)
5. **Parar e validar**: `python -m radar.evaluate --capability audio` produz decisões justificadas
   ponta a ponta (quickstart.md, Cenários 1–2)

US1+US2 juntas já entregam o valor central desta feature — calibração (US3) e resiliência de
fallback (US4) são refinamentos sobre uma base que já funciona.

### Entrega incremental

1. Setup + Foundational → base pronta
2. User Story 1 → validar isoladamente (classificação em lote)
3. User Story 2 → validar isoladamente (decisão justificada) — **MVP completo aqui**
4. User Story 3 → validar isoladamente (calibração)
5. User Story 4 → validar isoladamente (resiliência de fallback)
6. Polish

---

## Notes

- `[P]` = arquivos diferentes, sem dependência entre as tarefas.
- `[US1]`/`[US2]`/`[US3]`/`[US4]` mapeiam para as user stories de `spec.md`.
- Escrever os testes antes da implementação da fase correspondente; confirmar que falham primeiro.
- Nenhum teste chama a API real de Gemini/OpenRouter — `llm.py` é sempre mockado nos testes
  automatizados (quickstart.md, Pré-requisitos); uma chamada real de fumaça é manual, fora do
  escopo do `pytest`.
- T021 (atualizar `CLAUDE.md` §7) só depois de T015 confirmar que o schema de `data-model.md` está
  correto na prática — mesma ordem que `001`/`002` seguiram.
