# Contract: CLI de coleta

**Feature**: `001-coleta-github` | **Date**: 2026-07-28

O projeto é uma ferramenta de linha de comando de uso interno (mantenedor único, execução manual —
Assumptions da spec). O contrato é o comportamento observável da CLI: argumentos, código de saída,
e formato do que aparece em stdout/stderr. Nenhuma API HTTP é exposta por esta feature.

## Invocação

```
python -m radar.collect [--capability <slug>]
```

Sem `--capability`: roda as 12 capacidades do mapa (User Story 2). Com `--capability <slug>`:
roda só a capacidade indicada (User Story 1, FR-010). `<slug>` MUST ser um dos 12 valores válidos
de `CLAUDE.md` §2 (`pauta`, `pesquisa`, `roteiro`, `audio`, `video`, `arte`, `legenda`,
`publicacao`, `metricas`, `orquestracao`, `observabilidade`, `ativos`); slug desconhecido é erro de
validação de argumento (falha antes de qualquer chamada à API).

## Pré-condição de autenticação (FR-012)

Se `GITHUB_TOKEN` não estiver definido no ambiente, o processo **MUST** falhar imediatamente, antes
de qualquer requisição, com mensagem clara e código de saída ≠ 0. Nunca tenta prosseguir sem
autenticação.

## Saída durante a execução (Clarifications, sessão 2026-07-28)

- Ao iniciar uma pausa por rate limit primário: mensagem em stderr indicando que a execução está
  pausada e até quando (não silêncio).
- Ao retomar de uma pausa: mensagem em stderr confirmando a retomada.
- Nenhuma atualização contínua é exigida durante a pausa em si (Opção A escolhida na
  clarificação — só início e fim).

## Saída ao final (FR-011)

Resumo em stdout, uma linha por capacidade processada nesta execução, marcando cada uma como:

- `<slug>: N candidatos` — busca concluída, N ≥ 0 candidatos associados (N=0 é resultado válido,
  não erro).
- `<slug>: falhou — <motivo>` — busca não completou; nunca aparece com a mesma marcação de "0
  candidatos".

## Código de saída

- `0`: execução concluiu, mesmo que uma ou mais capacidades tenham `status = 'falhou'`
  individualmente (FR-009 — falha isolada não aborta a execução inteira).
- `≠0`: falha que impede a execução de sequer começar (ex.: `GITHUB_TOKEN` ausente, argumento
  `--capability` inválido).

## Fora deste contrato

Formato exato das mensagens (texto livre vs. estruturado/JSON) é decisão de implementação, não de
contrato — nenhum outro sistema consome esta saída além do mantenedor lendo o terminal (Assumptions
da spec: execução manual, sem automação downstream nesta feature).
