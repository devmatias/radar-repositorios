"""Classificação em lote: repositório -> capacidade(s) + resumo (etapa 5, CLAUDE.md §4).

Nunca uma chamada por repositório — agrupa o lote inteiro numa única chamada de LLM (FR-003).
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel

from radar.capabilities import CAPABILITIES_BY_SLUG
from radar.llm import (
    CLASSIFY_MODEL,
    UNTRUSTED_CONTENT_INSTRUCTION,
    LLMClient,
    wrap_untrusted_content,
)

# FR-001 exige classificar "nas 12 capacidades de CLAUDE.md §2" — sem listar os slugs
# explicitamente aqui, o modelo inventa texto livre (achado ao rodar contra dados reais,
# 2026-07-30) que não bate com nenhum slug de `capabilities.py`.
_VALID_SLUGS = ", ".join(sorted(CAPABILITIES_BY_SLUG))

_SYSTEM_INSTRUCTION = (
    "Você é um classificador que mapeia repositórios do GitHub para capacidades de uma fábrica "
    "de conteúdo multiagente. Para cada repositório do lote, responda com as capacidades que ele "
    f"cobre usando exclusivamente estes slugs (nunca texto livre, nunca traduza ou parafraseie): "
    f"{_VALID_SLUGS}. Pode ser mais de um slug, ou nenhum se não servir para nenhuma. Inclua "
    "também um resumo objetivo do que ele faz, como se integra, e seus requisitos técnicos.\n\n"
    + UNTRUSTED_CONTENT_INSTRUCTION
)


class RepoClassification(BaseModel):
    repo_id: int
    capabilities: list[str]
    summary: str


class ClassificationBatch(BaseModel):
    results: list[RepoClassification]


@dataclass(frozen=True)
class RepoCandidate:
    """Um repositório sobrevivente: identidade, metadados (001-coleta-github) e conteúdo
    enriquecido (002-triagem) — compartilhado por `classify.py` e `score.py`, que usam
    subconjuntos diferentes dos campos."""

    repo_id: int
    owner: str
    name: str
    description: str | None
    license_spdx: str | None
    stars: int | None
    forks: int | None
    pushed_at: str | None
    readme_text: str | None
    license_text: str | None
    manifest_text: str | None


def build_prompt(candidates: list[RepoCandidate]) -> str:
    """Monta o prompt do lote, delimitando conteúdo de terceiros de cada repositório
    (Princípio VI, research.md §3 de 003-avaliacao)."""
    parts = ["Classifique os repositórios a seguir:\n"]
    for candidate in candidates:
        parts.append(f"\n## Repositório {candidate.repo_id}: {candidate.owner}/{candidate.name}")
        if candidate.description:
            parts.append(
                f"Descrição (metadado da API, não é conteúdo de terceiros): {candidate.description}"
            )
        if candidate.readme_text:
            parts.append(
                wrap_untrusted_content(f"readme:{candidate.repo_id}", candidate.readme_text)
            )
        if candidate.license_text:
            parts.append(
                wrap_untrusted_content(f"license:{candidate.repo_id}", candidate.license_text)
            )
        if candidate.manifest_text:
            parts.append(
                wrap_untrusted_content(f"manifest:{candidate.repo_id}", candidate.manifest_text)
            )
    return "\n".join(parts)


def candidate_content_size(candidate: RepoCandidate) -> int:
    """Tamanho em caracteres do conteúdo de terceiros de um candidato — usado por evaluate.py
    para dividir lotes grandes em chamadas menores (llm.chunk_by_size, llm.MAX_BATCH_CHARS)."""
    return (
        len(candidate.readme_text or "")
        + len(candidate.license_text or "")
        + len(candidate.manifest_text or "")
    )


def classify_batch(
    client: LLMClient, candidates: list[RepoCandidate]
) -> dict[int, RepoClassification]:
    """Classifica um lote inteiro numa única chamada (FR-001, FR-002, FR-003). Um repositório
    cuja lista de capacidades vier vazia continua no dict de retorno (com `capabilities == []`) —
    quem chama (evaluate.py) simplesmente não gera avaliação para ele, sem forçar encaixe
    (spec.md Edge Cases).

    Slugs fora de `CAPABILITIES_BY_SLUG` são descartados da resposta do modelo (defesa em
    profundidade — a instrução de sistema já restringe ao vocabulário, mas um modelo pode
    alucinar mesmo assim)."""
    if not candidates:
        return {}
    prompt = build_prompt(candidates)
    batch = client.generate_structured(
        model=CLASSIFY_MODEL,
        prompt=prompt,
        system_instruction=_SYSTEM_INSTRUCTION,
        response_schema=ClassificationBatch,
    )
    results = {}
    for result in batch.results:
        valid_capabilities = [c for c in result.capabilities if c in CAPABILITIES_BY_SLUG]
        results[result.repo_id] = result.model_copy(update={"capabilities": valid_capabilities})
    return results
