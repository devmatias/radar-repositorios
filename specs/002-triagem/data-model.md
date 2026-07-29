# Data Model: Triagem — filtro heurístico e enriquecimento

**Feature**: `002-triagem` | **Date**: 2026-07-29

## Entidades

### `repos`, `repo_capabilities`, `collection_runs`, `http_cache` — reaproveitadas sem alteração

Schema já definido e implementado na feature `001-coleta-github` (ver
`specs/001-coleta-github/data-model.md`). Esta feature lê `repos` (para aplicar os critérios de
FR-002 a FR-004, que dependem só de `archived`, `pushed_at`, `license_spdx`) e escreve nas duas
tabelas novas abaixo — nenhuma migração no schema existente.

`http_cache` deixa de ser inerte nesta feature: `GET /repos/{owner}/{repo}` (research.md §2) é um
endpoint REST comum, com suporte a requisição condicional (`ETag`), diferente do endpoint de busca
que a feature `001` descobriu não suportar cache condicional.

### `screening_results` — **nova**

Resultado do filtro heurístico (US1, FR-001 a FR-007) para cada repositório. Uma linha por
repositório — reexecução sobrescreve, não acumula histórico (mesmo padrão de `repos.collected_at`
na feature `001`).

```sql
CREATE TABLE IF NOT EXISTS screening_results (
    repo_id INTEGER PRIMARY KEY REFERENCES repos(id),
    status TEXT NOT NULL CHECK(status IN ('sobrevivente', 'descartado')),
    reason TEXT,                    -- NULL quando status = 'sobrevivente'; obrigatório quando 'descartado' (FR-007)
    screened_at TEXT NOT NULL,      -- ISO-8601 UTC, Princípio III
    pushed_at_snapshot TEXT,        -- metadados de `repos` no momento da triagem — usados para detectar mudança (FR-013)
    archived_snapshot BOOLEAN,
    license_snapshot TEXT
);
```

`reason` é um valor fechado, um por critério de descarte: `'arquivado'`, `'sem_atividade_recente'`,
`'licenca_incompativel'`, `'sem_readme'`, `'fork_sem_contribuicao_propria'`. Enum de domínio em
PT-BR com underscore (snake_case), coerente com a convenção já usada em `collection_runs.status`
(`'ok'`/`'falhou'`).

Os três campos `*_snapshot` existem só para permitir FR-012/FR-013: numa reexecução, comparar o
snapshot salvo contra o valor atual em `repos` decide se o resultado antigo pode ser reaproveitado
(sem mudança) ou se o repositório precisa ser reavaliado do zero (mudou).

### `enriched_content` — **nova**

Conteúdo obtido para repositórios sobreviventes (US2, FR-008/FR-009). Uma linha por repositório,
mesma política de sobrescrita.

```sql
CREATE TABLE IF NOT EXISTS enriched_content (
    repo_id INTEGER PRIMARY KEY REFERENCES repos(id),
    readme_present BOOLEAN NOT NULL,
    readme_text TEXT,               -- NULL quando readme_present = 0 (nunca ocorre nesta feature — sem README já foi descartado em screening_results — mas o campo existe para o caso de um FR futuro relaxar o critério)
    license_present BOOLEAN NOT NULL,
    license_text TEXT,
    manifest_filename TEXT,         -- 'pyproject.toml' | 'package.json' | NULL
    manifest_present BOOLEAN NOT NULL,
    manifest_text TEXT,
    enriched_at TEXT NOT NULL       -- ISO-8601 UTC
);
```

## Relacionamentos

```
repos (1) ──1:1── screening_results   (todo repo triado tem no máximo uma linha)
repos (1) ──1:1── enriched_content    (só repos com screening_results.status = 'sobrevivente')
```

`enriched_content.repo_id` não tem `CHECK` de banco amarrando a `screening_results.status =
'sobrevivente'` (SQLite não suporta `CHECK` entre tabelas) — a regra é aplicada em código
(`triage.py`), não no schema.

## Regras de validação (derivadas dos requisitos)

| Regra | Requisito de origem |
|---|---|
| `screening_results.reason` preenchido quando `status = 'descartado'`, `NULL` quando `'sobrevivente'` | FR-007 |
| `enriched_content` só existe para `repo_id` com `screening_results.status = 'sobrevivente'` | FR-008 (aplicada em código) |
| `enriched_content.readme_present = 1` sempre, nesta feature (repositório sem README já foi descartado antes de chegar ao enriquecimento) | FR-005 + FR-008 |
| `enriched_content.license_present`/`manifest_present` podem ser `0` sem erro | FR-009 (ausência é estado válido, não falha) |
| Nenhuma linha de `screening_results`/`enriched_content` sem `screened_at`/`enriched_at` | Princípio III |

## Transições de estado

`screening_results.status`: avaliado do zero a cada execução cujo snapshot de metadados mudou
(FR-013); reaproveitado sem nova avaliação quando o snapshot é idêntico ao da última execução
(FR-012). Não existe estado intermediário — a triagem de um repositório é síncrona e completa
dentro de uma única chamada de `filters.py`.

`enriched_content`: criado na primeira vez que um repositório sobrevive à triagem; sobrescrito
apenas se `screening_results` for reavaliado e o repositório continuar sobrevivente (uma mudança
de metadados que não afeta README/LICENSE/manifesto não obriga re-download — mas como o gatilho de
reavaliação já é "metadados relevantes mudaram", e não há como saber sem reabrir a Contents API se
o conteúdo dos arquivos também mudou, a implementação re-busca o conteúdo sempre que
`screening_results` é reavaliado, por simplicidade; otimizar esse caso específico fica para quando
o custo real justificar, YAGNI).

## Nota para `CLAUDE.md` §7

Este data model estende o schema documentado em `CLAUDE.md` §7 com `screening_results` e
`enriched_content`. Propagação para o documento estável fica para depois da implementação validar
o desenho (mesmo padrão adotado em `001-coleta-github`).
