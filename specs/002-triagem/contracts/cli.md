# Contract: CLI de triagem

**Feature**: `002-triagem` | **Date**: 2026-07-29

Mesmo padrão de contrato da feature `001-coleta-github`: ferramenta de linha de comando de uso
interno, comportamento observável em stdout/stderr e código de saída. Nenhuma API HTTP exposta.

## Invocação

```
python -m radar.triage [--capability <slug>] [--db <caminho>]
```

Sem `--capability`: triagem roda sobre todo repositório já coletado em `repos` (join implícito com
`repo_capabilities` para cobrir as 12). Com `--capability <slug>`: roda só sobre os repositórios
associados àquela capacidade. `<slug>` inválido é erro de validação de argumento, mesma regra da
feature `001` (`contracts/cli.md` daquela feature).

## Pré-condição (FR-001, herdada de `001-coleta-github`)

Esta feature **não descobre** repositórios novos — opera sobre o que já existe em `repos`
(Assumptions do spec.md). Se o banco não tiver nenhum repositório para a capacidade pedida (nunca
coletado, ou coletado com zero candidatos), a triagem processa zero repositórios e reporta isso
como resultado válido, não como erro — mesma filosofia de FR-011 da feature `001` ("zero resultado"
não é "falhou").

Autenticação (`GITHUB_TOKEN`) segue obrigatória, mesma regra de `001` (FR-012 daquela feature) —
esta feature ainda chama a API do GitHub (`GET /repos/{owner}/{repo}`, Contents API, Compare API).

## Saída ao final

Resumo em stdout, uma linha por capacidade processada (ou uma única linha `total` quando rodado sem
`--capability` e o agrupamento por capacidade não fizer sentido porque um repositório pode
pertencer a mais de uma):

```
<slug>: N sobreviventes, M descartados (arquivado: a, sem_atividade_recente: b, licenca_incompativel: c, sem_readme: d, fork_sem_contribuicao_propria: e)
```

Cada repositório é contado uma vez por capacidade à qual está associado — um repositório em duas
capacidades aparece na contagem de ambas (mesmo modelo de `repo_capabilities`, feature `001`).

## Falha de rede isolada (FR-014)

Uma falha ao buscar README/LICENSE/manifesto/detalhe de um repositório específico não interrompe a
execução — o repositório fica sem `enriched_content` nesta rodada e pode ser reprocessado na
próxima (mesmo espírito de FR-009 da feature `001`: falha isolada não aborta o lote). Não entra na
contagem de "descartado" (descarte é só por critério da rubrica, FR-002 a FR-006) nem na de
"sobrevivente" (não foi enriquecido) — soma-se separadamente como `X pendentes por erro de rede`.

## Código de saída

- `0`: execução concluiu, mesmo com repositórios pendentes por erro de rede isolado.
- `≠0`: falha que impede a execução de sequer começar (`GITHUB_TOKEN` ausente, `--capability`
  inválido, banco de dados inacessível).

## Fora deste contrato

Formato exato das mensagens é decisão de implementação — mesma justificativa da feature `001`
(execução manual, sem automação downstream consumindo esta saída).
