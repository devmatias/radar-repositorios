# Contract: CLI de curadoria

**Feature**: `004-curadoria` | **Date**: 2026-07-29

Mesmo padrão de contrato de `001`/`002`/`003`: ferramenta de linha de comando de uso interno,
comportamento observável em stdout/stderr, código de saída e arquivos gerados. Nenhuma API HTTP
exposta.

## Invocação

```
python -m radar.curate [--capability <slug>] [--db <caminho>] [--docs-dir <caminho>]
```

Sem `--capability`: publica todas as avaliações vigentes de todas as capacidades. Com
`--capability <slug>`: publica só as avaliações vigentes daquela capacidade — `docs/radar.md`
ainda é regenerado por inteiro (FR-008), já que ele agrega todas as capacidades independente do
filtro pedido nesta execução.

`--docs-dir`: raiz onde `repos/` e `radar.md` são escritos (default: `docs/`) — existe para
permitir apontar para um diretório temporário em teste, sem exigir mock de sistema de arquivos.

## Pré-condições

- `evaluations` deve ter pelo menos uma linha para o escopo pedido; escopo vazio é resultado
  válido (nenhuma ficha gerada, `docs/radar.md` regenerado mesmo assim, possivelmente vazio para
  aquela capacidade) — não é erro (mesma filosofia de FR-011 em `001-coleta-github`).
- `GITHUB_TOKEN` DEVE estar definida (mesma pré-condição de `001`/`002`) — usada por `get_repo`
  para confirmar relação de fork (research.md §1). Ausência falha imediatamente, antes de qualquer
  requisição, mesmo padrão de `MissingTokenError`.

## Saída ao final

Resumo em stdout:

```
<slug ou 'total'>: N fichas publicadas, M consolidadas por dedup, K sinalizadas como possível duplicata
docs/radar.md atualizado com P repositórios adotados em Q capacidades
```

## Falha isolada

Uma falha ao consultar `get_repo` para um repositório específico (rede, erro de API) NÃO DEVE
interromper a publicação dos demais — o repositório afetado é tratado como sem relação de fork
confirmável (mais conservador: não deduplica por falta de evidência, spec.md Edge Cases) e ainda
recebe sua ficha normalmente.

## Código de saída

- `0`: execução concluiu, mesmo com falhas isoladas de verificação de fork.
- `≠0`: falha que impede a execução de sequer começar (`GITHUB_TOKEN` ausente, `--capability`
  inválido, banco de dados inacessível, `--docs-dir` não gravável).

## Fora deste contrato

Formato textual exato de cada ficha além dos campos exigidos por FR-005/FR-006 é decisão de
implementação — mesma justificativa das features anteriores (execução manual, sem automação
downstream consumindo esta saída além do próprio mantenedor lendo os arquivos).
