# Data Model: Avaliação — classificação por LLM e rubrica

**Feature**: `003-avaliacao` | **Date**: 2026-07-29

## Entidades

### `repos`, `repo_capabilities`, `screening_results`, `enriched_content` — reaproveitadas sem alteração

Schema definido nas features `001-coleta-github` e `002-triagem`. Esta feature lê
`screening_results.status = 'sobrevivente'` para saber quais repositórios avaliar, e
`enriched_content` (`readme_text`/`license_text`/`manifest_text`) como o material que entra no
prompt de classificação — nenhuma tabela existente é alterada.

### `evaluations` — **materializada agora**, prevista em `CLAUDE.md` §7 desde a primeira versão do documento

Ao contrário de `screening_results`/`enriched_content` (criadas durante `002-triagem`),
`evaluations` já existia na descrição do schema em `CLAUDE.md` §7 desde antes da feature `001`
começar — mas nenhuma feature anterior chegou a executar o `CREATE TABLE`. É esta feature que a
materializa de fato.

```sql
CREATE TABLE IF NOT EXISTS evaluations (
    id INTEGER PRIMARY KEY,
    repo_id INTEGER NOT NULL REFERENCES repos(id),
    capability_slug TEXT NOT NULL,
    decision TEXT NOT NULL CHECK(decision IN ('adotar', 'observar', 'rejeitar')),
    reason TEXT NOT NULL,
    tech_notes TEXT,
    business_notes TEXT,
    blockers TEXT,
    evaluated_at TEXT NOT NULL,
    expires_at TEXT,
    pushed_at_snapshot TEXT,
    archived_snapshot BOOLEAN,
    license_snapshot TEXT
);
```

**Diferença deliberada em relação a `screening_results`/`enriched_content`**: aquelas duas têm
`repo_id` como chave primária (sobrescritas a cada reexecução — só o estado mais recente importa).
`evaluations` usa `id` autoincremento como chave primária e **acumula histórico** — cada
(re)avaliação de um par (repositório, capacidade) gera uma linha nova, nunca sobrescreve uma
anterior. Isso é necessário porque a User Story 3 (calibração) e o Princípio V da constituição
("usar avaliações anteriores... como contexto") só fazem sentido se o histórico existir de fato —
sobrescrever apagaria exatamente o sinal que a calibração precisa ler.

`reason`, `tech_notes`, `business_notes`: `reason` é a justificativa curta e obrigatória da decisão
(FR-007); `tech_notes`/`business_notes` guardam o detalhamento por eixo da rubrica (CLAUDE.md
§3.1/§3.2), incluindo o resumo produzido pela classificação (o que o repositório faz, como integra,
requisitos técnicos — Key Entity "Classificação" do spec.md, que não vira tabela própria porque é
insumo consumido e persistido dentro da própria avaliação, não um registro independente).

`blockers`: lista em texto livre dos critérios da rubrica que dispararam bloqueio quando
`decision = 'rejeitar'` (FR-007) — ex.: `"licença AGPL-3.0-only; manutenção > 12 meses"`. Sem
tabela relacional própria — a rubrica tem poucos critérios de bloqueio possíveis (CLAUDE.md §3.2),
não há necessidade de normalizar isso ainda (YAGNI).

`expires_at`: `NULL` quando `decision != 'adotar'` (FR-008 só exige expiração para "adotar", CLAUDE.md
§6). `pushed_at_snapshot`/`archived_snapshot`/`license_snapshot`: mesmo padrão de
`screening_results` (`002-triagem`) — usados para detectar se o repositório mudou o suficiente
desde a última avaliação para justificar reavaliar mesmo sem `expires_at` ter passado (FR-010,
CLAUDE.md §6: "rejeitado... a menos que o motivo tenha mudado").

## Relacionamentos

```
repos (1) ──< evaluations >── (N) capacidades (uma linha por avaliação, histórico completo)
screening_results.status = 'sobrevivente' → filtro de quais repos entram nesta feature
enriched_content → conteúdo que alimenta o prompt de classificação/scoring
```

`evaluations` não tem `UNIQUE (repo_id, capability_slug)` — o par se repete propositalmente ao
longo do tempo (histórico). "A avaliação vigente" de um par é sempre a linha de maior
`evaluated_at` para aquele `(repo_id, capability_slug)`.

## Regras de validação (derivadas dos requisitos)

| Regra | Requisito de origem |
|---|---|
| `evaluations.decision` só `'adotar'`, `'observar'` ou `'rejeitar'` | FR-006 |
| `evaluations.reason` nunca vazio | FR-007, Princípio V |
| `evaluations.blockers` preenchido quando `decision = 'rejeitar'` | FR-007 |
| `evaluations.expires_at` preenchido apenas quando `decision = 'adotar'`, igual a `evaluated_at` + 90 dias | FR-008, CLAUDE.md §6 |
| `evaluations.evaluated_at` nunca vazio, ISO-8601 UTC | FR-008, Princípio III |
| Repositório com avaliação vigente (não expirada, sem mudança de snapshot) não gera nova linha | FR-010 |

## Transições de estado

Não há update in-place: cada execução de `python -m radar.evaluate` que decide reavaliar um par
(repositório, capacidade) **insere** uma nova linha em `evaluations`, nunca atualiza uma existente.
"Avaliação vigente" é sempre derivada por consulta (`ORDER BY evaluated_at DESC LIMIT 1`), não por
um campo de estado mutável — decisão consistente com o Princípio V (decisão passada não é dado
descartável) e com a necessidade de histórico da User Story 3.

**Critério para pular reavaliação (FR-010)**, aplicado antes de qualquer chamada de LLM:
1. Existe uma linha para `(repo_id, capability_slug)`.
2. **E** (`decision = 'adotar'` **e** `expires_at` no futuro) **ou** (`decision` em
   `('observar', 'rejeitar')` **e** `pushed_at`/`archived`/`license_spdx` atuais de `repos` são
   idênticos ao snapshot da última avaliação).

Caso contrário, reavalia do zero — mesmo padrão de comparação de snapshot já estabelecido em
`002-triagem` (`data-model.md` daquela feature).

## Nota para `CLAUDE.md` §7

`evaluations` já está descrita em `CLAUDE.md` §7 desde a primeira versão do documento — mas sem os
três campos de snapshot (`pushed_at_snapshot`, `archived_snapshot`, `license_snapshot`), que são
novos aqui. Propagação para o documento estável fica para depois da implementação validar o desenho
(mesmo padrão de `001`/`002`).
