# Quickstart: Coleta via API do GitHub

**Feature**: `001-coleta-github` | **Date**: 2026-07-28

Roteiro de validação executável — prova que a feature funciona ponta a ponta, sem duplicar código
de implementação (esse fica em `tasks.md` e no código-fonte).

## Pré-requisitos

- Python 3.11+ instalado.
- `GITHUB_TOKEN` definido no ambiente (`.env`, nunca versionado — constituição, Restrições
  Técnicas), com escopo de leitura pública.
- Dependências instaladas (`requests` — ver `research.md` §1).
- Banco SQLite ainda não precisa existir; a primeira execução cria as tabelas (`CREATE TABLE IF
  NOT EXISTS`, ver `data-model.md`).

## Cenário 1 — validar User Story 1 (uma capacidade)

```
python -m radar.collect --capability audio
```

**Esperado**: stdout termina com uma linha `audio: N candidatos` (N ≥ 0). Consultando o SQLite,
`repo_capabilities` tem N linhas com `capability_slug = 'audio'`, e cada `repos` referenciada tem
`collected_at` preenchido. Comparar manualmente 2–3 resultados com uma busca equivalente em
`github.com/search` confirma que os repositórios batem.

## Cenário 2 — validar User Story 2 (as 12 capacidades)

```
python -m radar.collect
```

**Esperado**: stdout tem uma linha de resumo para cada uma das 12 capacidades de `CLAUDE.md` §2 —
nenhuma ausente. `collection_runs` tem 12 novas linhas (uma por capacidade), cada uma com
`finished_at` preenchido e `status` em `'ok'` ou `'falhou'`.

## Cenário 3 — validar User Story 3 (repetição sem duplicar)

```
python -m radar.collect --capability audio
python -m radar.collect --capability audio
```

**Esperado**: rodar duas vezes seguidas não aumenta o número de linhas em `repos` para os mesmos
repositórios (checar `SELECT COUNT(*) FROM repos WHERE owner = ? AND name = ?` antes/depois — deve
permanecer 1). Requisições cujo `ETag` não mudou devolvem `304` (visível no log/verbose, se
habilitado) e não descontam do rate limit primário (checar `GET /rate_limit` antes/depois).

## Cenário 4 — validar FR-012 (falha rápida sem token)

```
GITHUB_TOKEN= python -m radar.collect --capability audio
```

**Esperado**: processo encerra imediatamente (nenhuma requisição HTTP disparada), código de saída
≠ 0, mensagem de erro clara sobre a credencial ausente.

## Cenário 5 — validar a Clarification sobre pausa (FR-007)

Difícil de forçar deterministicamente sem esgotar o rate limit de propósito. Validação por
inspeção de código é aceitável aqui: confirmar que o caminho de `x-ratelimit-remaining == 0` emite
mensagem em stderr antes de dormir e outra ao retomar, e que o tempo de espera corresponde a
`x-ratelimit-reset - agora` (não a uma sequência de backoff).
