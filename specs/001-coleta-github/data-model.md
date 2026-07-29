# Data Model: Coleta via API do GitHub

**Feature**: `001-coleta-github` | **Date**: 2026-07-28

## Entidades

### `repos` — já definida em `CLAUDE.md` §7, reaproveitada sem alteração

```sql
CREATE TABLE IF NOT EXISTS repos (
    id INTEGER PRIMARY KEY,
    owner TEXT NOT NULL,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    description TEXT,
    language TEXT,
    license_spdx TEXT,
    stars INTEGER,
    forks INTEGER,
    contributors INTEGER,
    open_issues INTEGER,
    archived BOOLEAN NOT NULL DEFAULT 0,
    pushed_at TEXT,               -- ISO-8601 UTC
    collected_at TEXT NOT NULL,   -- ISO-8601 UTC — Princípio III, nunca nulo
    UNIQUE (owner, name)          -- FR-005: chave de dedupe
);
```

### `repo_capabilities` — **nova**, não existia em `CLAUDE.md` §7

O Key Entity "Capacidade" da spec diz explicitamente: *"Um repositório pode estar associado a mais
de uma capacidade."* O schema original só tinha `evaluations.capability_slug`, que é preenchido na
etapa de **avaliação** (feature 003), fora do escopo desta feature. Sem esta tabela, a associação
repo↔capacidade descoberta durante a **coleta** (FR-001, FR-004) não tem onde ser persistida.

```sql
CREATE TABLE IF NOT EXISTS repo_capabilities (
    repo_id INTEGER NOT NULL REFERENCES repos(id),
    capability_slug TEXT NOT NULL,
    found_at TEXT NOT NULL,   -- ISO-8601 UTC, primeira vez que essa associação foi vista
    PRIMARY KEY (repo_id, capability_slug)
);
```

### `collection_runs` — **nova**, não existia em `CLAUDE.md` §7

Necessária para satisfazer FR-009/FR-011 (Clarifications, sessão 2026-07-28): o resumo final
precisa distinguir "capacidade sem resultado relevante" de "capacidade cuja busca falhou". Sem
persistir o resultado da tentativa em si, um repositório com zero linhas em `repos` para aquela
capacidade é indistinguível de uma falha de rede — exatamente a ambiguidade que a segunda
clarificação resolveu. Também é a base para "decidir quando repetir uma busca" (spec, Key
Entities).

```sql
CREATE TABLE IF NOT EXISTS collection_runs (
    id INTEGER PRIMARY KEY,
    capability_slug TEXT NOT NULL,
    started_at TEXT NOT NULL,     -- ISO-8601 UTC
    finished_at TEXT,             -- ISO-8601 UTC; NULL enquanto em andamento
    status TEXT NOT NULL CHECK(status IN ('ok', 'falhou')),
    candidates_found INTEGER,     -- contagem de repos associados nesta execução; NULL se falhou antes de qualquer resultado
    error_message TEXT            -- preenchido apenas quando status = 'falhou'
);
```

`status` usa os mesmos valores em português que `evaluations.decision` já estabeleceu como
convenção (`CLAUDE.md` §7) — enum de domínio em PT-BR, nomes de tabela/coluna em inglês.

### `http_cache` — adicionada durante a implementação (2026-07-28), não prevista neste documento originalmente

Necessária para persistir o cache condicional (`ETag`) entre execuções (FR-008, research.md §3).
Um dicionário/arquivo em memória não sobrevive entre invocações separadas de `python -m
radar.collect` — cada execução é um processo novo. SQLite já é a fonte de verdade do projeto, então
o cache entra como mais uma tabela em vez de um mecanismo de arquivo separado.

```sql
CREATE TABLE IF NOT EXISTS http_cache (
    cache_key TEXT PRIMARY KEY,   -- URL + parâmetros ordenados, ex. "https://.../search?q=..."
    etag TEXT NOT NULL,
    response_json TEXT NOT NULL,  -- corpo da resposta serializado, reusado em 304
    cached_at TEXT NOT NULL       -- ISO-8601 UTC
);
```

**Achado real na implementação:** a API de busca do GitHub (`/search/repositories`, o único
endpoint que esta feature chama) devolve `Cache-Control: no-cache` e **nunca** um header `ETag` —
o mecanismo acima está correto e funcional, mas fica **inerte** para este endpoint especificamente
(sem `ETag` na resposta, nada é gravado em `http_cache`, e nenhuma chamada futura pode enviar
`If-None-Match`). A tabela e o código permanecem porque são infraestrutura genérica reaproveitável
por um endpoint que devolva `ETag` (ex.: `GET /repos/{owner}/{repo}` na etapa de enriquecimento,
feature `002-triagem`) — mas, para `001-coleta-github`, `FR-008` não é satisfeito por cache
condicional na prática. Detalhe completo em `research.md` §3.

## Relacionamentos

```
repos (1) ──< repo_capabilities >── (N) capacidades (slug, não é tabela — vem de CLAUDE.md §2)
collection_runs — independente, uma linha por (capacidade, tentativa de busca)
```

`collection_runs` não referencia `repos` diretamente: uma execução que falhou não tem repositório
nenhum para referenciar, e mesmo uma execução bem-sucedida é sobre a *tentativa*, não sobre um
repositório específico — a ligação com os repositórios encontrados é indireta, via
`repo_capabilities.found_at` próximo ao `collection_runs.started_at` da mesma capacidade.

## Regras de validação (derivadas dos requisitos)

| Regra | Requisito de origem |
|---|---|
| `repos.collected_at` nunca nulo | FR-003, Princípio III |
| `(owner, name)` único em `repos` | FR-005 |
| `repo_capabilities` não duplica o par `(repo_id, capability_slug)` | FR-005 (dedupe também vale para a associação) |
| `collection_runs.status` só `'ok'` ou `'falhou'`, nunca ambíguo | FR-009, FR-011 |
| `collection_runs.error_message` preenchido quando `status = 'falhou'` | FR-011 (resumo precisa saber o motivo) |

## Transições de estado

`collection_runs`: `started_at` setado no início da busca de uma capacidade → `finished_at` e
`status` setados ao final (sucesso ou falha). Não há estado intermediário persistido — uma
execução interrompida no meio (edge case da spec) fica com `finished_at IS NULL`, o que por si só
sinaliza "não concluiu", sem precisar de um terceiro valor de `status`.

## Nota para `CLAUDE.md` §7

Este data model **estende** o schema documentado em `CLAUDE.md` §7 com `repo_capabilities` e
`collection_runs`. `CLAUDE.md` §7 não foi atualizado ainda — fica como item de acompanhamento
depois que a implementação desta feature validar que o desenho aqui está correto (schema pode
mudar durante a implementação; propagar para o documento estável antes disso seria prematuro).
