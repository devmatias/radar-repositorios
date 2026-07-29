# Contract: CLI de avaliação

**Feature**: `003-avaliacao` | **Date**: 2026-07-29

Mesmo padrão de contrato de `001`/`002`: ferramenta de linha de comando de uso interno,
comportamento observável em stdout/stderr e código de saída. Nenhuma API HTTP exposta.

## Invocação

```
python -m radar.evaluate [--capability <slug>] [--db <caminho>]
```

Sem `--capability`: avalia todo repositório com `screening_results.status = 'sobrevivente'`,
agrupado por capacidade (via `repo_capabilities`). Com `--capability <slug>`: avalia só os
sobreviventes daquela capacidade. `<slug>` inválido é erro de validação de argumento, mesma regra
das features anteriores.

## Pré-condições

- `screening_results`/`enriched_content` devem existir (feature `002-triagem` já rodou) — repositório
  sem linha em `screening_results` ou com `status = 'descartado'` não é avaliado (Assumptions do
  spec.md: esta feature não faz triagem).
- `GEMINI_API_KEY` DEVE estar definida; se ausente, o processo falha imediatamente, antes de
  qualquer requisição, com mensagem clara e código de saída ≠ 0 (mesmo padrão de `GITHUB_TOKEN` em
  `001`, FR-012 daquela feature).
- `OPENROUTER_API_KEY` é opcional na inicialização — só é necessária no momento em que o fallback
  é de fato acionado (research.md §2); sua ausência não impede o início da execução, mas uma
  chamada de fallback sem a chave falha e o lote afetado fica pendente (mesmo tratamento de FR-012
  desta feature, ver abaixo).

## Saída ao final

Resumo em stdout, uma linha por capacidade processada:

```
<slug>: N adotar, M observar, K rejeitar, J ja_avaliados, P pendentes
```

- `ja_avaliados`: repositórios pulados por já terem avaliação vigente (FR-010) — não consultaram
  nenhum LLM nesta execução.
- `pendentes`: repositórios cujo lote falhou em toda a cadeia de fallback (FR-012) — sem avaliação
  registrada nesta execução, tentável de novo numa próxima rodada.

## Falha de lote isolada (FR-012)

Uma falha ao classificar ou pontuar um lote específico não interrompe os demais lotes da mesma
execução — mesmo espírito de FR-009 (`001`) e FR-014 (`002`): falha isolada não aborta o processo
inteiro.

## Código de saída

- `0`: execução concluiu, mesmo com lotes pendentes por falha isolada.
- `≠0`: falha que impede a execução de sequer começar (`GEMINI_API_KEY` ausente, `--capability`
  inválido, banco de dados inacessível).

## Fora deste contrato

Formato exato das mensagens, tamanho do lote enviado por chamada, e o schema JSON exato de resposta
do LLM são decisão de implementação (`/speckit-tasks`) — mesma justificativa das features
anteriores (execução manual, sem automação downstream consumindo esta saída).
