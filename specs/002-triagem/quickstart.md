# Quickstart: Triagem — filtro heurístico e enriquecimento

**Feature**: `002-triagem` | **Date**: 2026-07-29

Roteiro de validação executável. Pressupõe que `001-coleta-github` já rodou e que existe pelo
menos um repositório coletado em `data/radar.db` (ou outro banco apontado por `--db`).

## Pré-requisitos

- Tudo de `specs/001-coleta-github/quickstart.md` (Python, `GITHUB_TOKEN`, dependências).
- Banco com repositórios já coletados — ex.: `python -m radar.collect --capability audio` rodado
  antes (feature `001`).
- Schema novo (`screening_results`, `enriched_content`) criado automaticamente na primeira
  execução (`CREATE TABLE IF NOT EXISTS`, `data-model.md`).

## Cenário 1 — validar User Story 1 (filtro heurístico)

```
python -m radar.triage --capability audio
```

**Esperado**: stdout termina com uma linha de resumo (`contracts/cli.md`) mostrando sobreviventes e
descartados por motivo. Consultando o SQLite, todo repositório com `archived = 1` em `repos` tem
`screening_results.status = 'descartado'` e `reason = 'arquivado'`; todo repositório com
`pushed_at` há mais de 12 meses tem `reason = 'sem_atividade_recente'`; nenhum repositório com
`license_spdx` fora da lista bloqueada (research.md §3) foi descartado por licença.

**Verificar zero chamada de LLM**: nenhuma variável de ambiente de provedor de LLM precisa estar
definida para este comando funcionar — a ausência de erro de credencial de LLM já é evidência de
que a triagem não chama nenhum modelo (FR-001).

## Cenário 2 — validar User Story 2 (enriquecimento)

```sql
SELECT r.owner, r.name FROM repos r
JOIN screening_results s ON s.repo_id = r.id
WHERE s.status = 'sobrevivente' LIMIT 1;
```

Para o repositório retornado, checar `enriched_content`:

**Esperado**: `readme_present = 1` e `readme_text` não vazio (repositório sobrevivente sempre tem
README — critério FR-005 já garantiu isso na triagem). `license_present`/`manifest_present` podem
ser `0` ou `1` conforme o repositório real. `enriched_at` preenchido, ISO-8601 UTC.

**Verificar que não houve clonagem**: nenhum diretório `.git` novo aparece em disco fora de
`C:\Users\Usuário\Documents\claude\ideias\scraping\.git` (o próprio repositório do projeto) depois
de rodar a triagem — `git status` no diretório de trabalho não deve mostrar nada relacionado
(FR-010).

## Cenário 3 — validar User Story 3 (reexecução não repete trabalho)

```
python -m radar.triage --capability audio
python -m radar.triage --capability audio
```

**Esperado**: `screening_results.screened_at` e `enriched_content.enriched_at` **não mudam** na
segunda execução para repositórios cujos `pushed_at`/`archived`/`license_spdx` permaneceram iguais
(FR-012) — comparar os timestamps antes/depois da segunda chamada.

Para forçar o caminho de reavaliação (FR-013): atualizar manualmente `pushed_at` de um repositório
descartado por "sem_atividade_recente" para uma data recente, rodar a triagem de novo, e confirmar
que `screening_results.screened_at` mudou e que o repositório pode agora aparecer como
sobrevivente.

## Cenário 4 — validar critério de fork (research.md §2)

Escolher manualmente um fork conhecido sem commits próprios (ex.: um fork recém-criado sem nenhum
commit adicional, verificável em `github.com/{owner}/{repo}` pela mensagem "This branch is even
with {upstream}"), coletá-lo via `001-coleta-github` se ainda não estiver na base, e rodar a
triagem sobre ele.

**Esperado**: `screening_results.reason = 'fork_sem_contribuicao_propria'`.

## Cenário 5 — validar falha de rede isolada (FR-014)

**Correção registrada durante a implementação:** ao contrário do que esta seção previa, dá para
forçar isso deterministicamente — basta mockar uma resposta HTTP que levanta `ConnectionError`
(`tests/unit/test_triage_failure_paths.py`), sem precisar de inspeção de código nem de uma queda de
rede real:

```python
responses.add(responses.GET, "https://api.github.com/repos/acme/repo-x",
               body=ConnectionError("falha de rede simulada"))
```

**Esperado**: a execução conclui com código de saída `0`; o repositório afetado fica sem linha em
`enriched_content` (nem em `screening_results` com `status = 'descartado'`) — pendente, não
descartado, não sobrevivente confirmado; o resumo final inclui o segmento
`N pendentes por erro de rede`; os demais repositórios da mesma execução são processados
normalmente.
