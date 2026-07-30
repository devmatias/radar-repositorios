# Quickstart: Curadoria — deduplicação, fichas e radar consolidado

**Feature**: `004-curadoria` | **Date**: 2026-07-29

Roteiro de validação executável. Pressupõe que `003-avaliacao` já rodou e que existe pelo menos
uma linha em `evaluations`.

## Pré-requisitos

- Tudo de `specs/003-avaliacao/quickstart.md` (sem as chaves de LLM — esta feature não chama LLM).
- `GITHUB_TOKEN` definida (research.md §1 — usada por `get_repo`).
- Nenhuma nova dependência.

## Cenário 1 — validar User Story 1 (dedup de forks confirmados)

Preparar duas avaliações vigentes para repositórios onde um é fork confirmado do outro (mock de
`get_repo` devolvendo `fork: true`/`parent.full_name` apontando para o outro), com estrelas
diferentes.

```
python -m radar.curate --capability audio
```

**Esperado**: só existe ficha para o repositório com mais estrelas; o outro não tem arquivo próprio
em `docs/repos/`.

## Cenário 2 — validar User Story 2 (geração de fichas)

**Esperado**: para uma avaliação `adotar` com `tech_notes`/`business_notes` preenchidos, a ficha
gerada tem cabeçalho com os 6 campos fixos (repositório, URL, capacidade, decisão, licença, última
coleta) e corpo com as 5 seções (o que faz, como integra, custo de operação, bloqueios e alertas,
veredito). Para uma avaliação sem `tech_notes`/`business_notes`, a ficha ainda é gerada, usando só
o que existe (`reason`).

## Cenário 3 — validar User Story 3 (radar consolidado)

**Esperado**: `docs/radar.md` lista, agrupados por capacidade, só os repositórios com
`decision = 'adotar'` vigente — nenhum `observar`/`rejeitar` aparece.

Rodar a curadoria de novo depois de registrar uma nova avaliação (`003-avaliacao`) que muda um dos
repositórios listados de `adotar` para `rejeitar` (reavaliação, mesmo padrão de Cenário 3 de
`002-triagem` e Cenário 5 de `003-avaliacao`).

**Esperado**: o repositório reavaliado não aparece mais em `docs/radar.md` — a segunda execução
reflete o estado vigente, não o histórico.

## Cenário 4 — validar User Story 4 (sinalização de duplicidade não verificável)

Preparar dois repositórios com o mesmo nome normalizado (ex.: `speech-kit` e `Speech_Kit`), owners
diferentes, sem relação de fork confirmável.

**Esperado**: ambas as fichas são geradas normalmente, cada uma com uma nota citando o outro
repositório como possível duplicata — nenhum dos dois é omitido.

## Cenário 5 — validar idempotência (FR-008)

```
python -m radar.curate --capability audio
python -m radar.curate --capability audio
```

**Esperado**: a segunda execução produz exatamente o mesmo conteúdo de arquivo (bytes idênticos,
salvo timestamp se houver) — nenhum acúmulo, nenhuma duplicata de seção.

## Cenário 6 — validar falha isolada de verificação de fork

Mockar `get_repo` para falhar (erro de rede) para um repositório específico entre vários.

**Esperado**: os demais repositórios são publicados normalmente; o afetado recebe ficha própria
(tratado como sem relação de fork confirmável, por falta de evidência) — execução conclui com
código de saída `0`.
