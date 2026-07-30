# Data Model: Curadoria — deduplicação, fichas e radar consolidado

**Feature**: `004-curadoria` | **Date**: 2026-07-29

## Entidades persistidas (SQLite) — nenhuma tabela nova

Esta feature só **lê** `repos` e `evaluations` (`001-coleta-github`, `003-avaliacao`) — não grava
nenhuma linha em SQLite (spec.md FR-010). Duas consultas novas em `store.py`:

```python
def get_current_evaluations(conn) -> list[tuple[int, str, Evaluation]]:
    """Para cada par (repo_id, capability_slug) com pelo menos uma avaliação, a mais recente
    (maior evaluated_at) — o conjunto que esta feature publica."""

def get_repo_for_publication(conn, repo_id: int) -> "PublicationRepo":
    """Campos de `repos` necessários para a ficha e o desempate de dedup, incluindo
    `collected_at` (ausente de `RepoMetadata`/`_REPO_COLUMNS`, que o excluem de propósito —
    ver store.py, comentário histórico)."""
```

`get_current_evaluations` resolve "a avaliação vigente de cada par" com a mesma lógica de
`evaluations` já documentada em `003-avaliacao/data-model.md` (`ORDER BY evaluated_at DESC LIMIT
1`), mas para **todos os pares**, não um específico — `evaluate.py` usa a versão de um par por vez
(`get_latest_evaluation`); esta feature usa a versão "todos os pares" porque precisa do conjunto
inteiro para deduplicar e publicar.

## Entidades derivadas (não persistidas — geradas em disco)

### `PublicationRepo` (dataclass em `store.py`)

```python
@dataclass(frozen=True)
class PublicationRepo:
    repo_id: int
    owner: str
    name: str
    url: str
    license_spdx: str | None
    stars: int | None
    pushed_at: str | None
    collected_at: str
```

Campos suficientes para o cabeçalho da ficha (FR-005) e o critério de desempate de dedup (FR-002:
estrelas → `pushed_at` → `id`, este último implícito na ordem de leitura de `repos`).

### `ForkGroup` (in-memory, `dedupe.py`)

```python
@dataclass(frozen=True)
class ForkGroup:
    winner_repo_id: int
    superseded_repo_ids: list[int]
```

Resultado do agrupamento por `parent.full_name` (research.md §2) — nunca persistido; existe só
durante a execução de `python -m radar.curate`, para decidir quais pares repositório+capacidade
viram ficha e quais são omitidos com uma nota apontando para o vencedor.

### Ficha (`docs/repos/<owner>__<name>.md`, ou `<owner>__<name>__<capability_slug>.md`)

Materialização em arquivo de uma avaliação vigente (FR-004/FR-005/FR-006) — estrutura já fixada em
`CLAUDE.md` §7 e detalhada no `spec.md` desta feature. Nome de arquivo ganha o sufixo de capacidade
apenas quando o repositório tem mais de uma avaliação vigente (FR-009) — evita nome desnecessário
no caso comum (uma capacidade só).

### Radar consolidado (`docs/radar.md`)

Agregação por capacidade dos repositórios com `decision = 'adotar'` vigente (FR-007) — sempre
regenerado por inteiro (FR-008), nunca editado incrementalmente pela ferramenta.

## Relacionamentos

```
evaluations (N, histórico) ──> get_current_evaluations ──> avaliação vigente por par (repo, capacidade)
                                        │
                                        ▼
                              dedupe.py (ForkGroup, in-memory)
                                        │
                                        ▼
                    docs/repos/*.md (uma por par sobrevivente)  +  docs/radar.md (agregado)
```

## Regras de validação (derivadas dos requisitos)

| Regra | Requisito de origem |
|---|---|
| Ficha nunca gerada para o repositório "perdedor" de um `ForkGroup` | FR-002 |
| Ficha sempre gerada para avaliação vigente sem par de dedup | FR-004 |
| Cabeçalho da ficha nunca omite um dos seis campos fixos, mesmo com valor "desconhecida"/vazio | FR-005, Edge Cases |
| `docs/radar.md` nunca lista repositório com decisão diferente de `adotar` | FR-007 |
| Nenhuma escrita em `evaluations`/`repos` durante esta feature | FR-010 |

## Transições de estado

Não há estado persistido por esta feature — cada execução de `python -m radar.curate` é
determinística em relação ao estado atual de `evaluations`/`repos`: mesma entrada, mesma saída em
disco (idempotente, FR-008). Não existe "processado uma vez, não processa de novo" — ao contrário
de `001`/`002`/`003`, esta feature sempre regenera tudo a partir do estado atual, porque seu
trabalho é justamente refletir o estado mais recente, não economizar chamadas de rede caras (a
única chamada de rede aqui, `get_repo`, já é barata via `ETag`).

## Nota para `CLAUDE.md` §7

Nenhuma tabela nova — nada a propagar para "Modelo de dados (SQLite)". O único ajuste é
documentar `docs/repos/*.md` e `docs/radar.md` como saída desta feature na árvore de diretórios
(já prevista genericamente em `CLAUDE.md` §7, sem menção a qual feature os gera).
