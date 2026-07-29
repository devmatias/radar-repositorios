"""Classificação em lote: repositório -> capacidade(s) + resumo (etapa 5, CLAUDE.md §4).

Nunca uma chamada por repositório — agrupa o lote inteiro numa única chamada de LLM (FR-003).
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel

from radar.llm import (
    CLASSIFY_MODEL,
    UNTRUSTED_CONTENT_INSTRUCTION,
    LLMClient,
    wrap_untrusted_content,
)

_SYSTEM_INSTRUCTION = (
    "Você é um classificador que mapeia repositórios do GitHub para capacidades de uma fábrica "
    "de conteúdo multiagente. Para cada repositório do lote, responda com as capacidades que ele "
    "cobre (pode ser mais de uma, ou nenhuma se não servir para nenhuma) e um resumo objetivo do "
    "que ele faz, como se integra, e seus requisitos técnicos.\n\n" + UNTRUSTED_CONTENT_INSTRUCTION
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


def classify_batch(
    client: LLMClient, candidates: list[RepoCandidate]
) -> dict[int, RepoClassification]:
    """Classifica um lote inteiro numa única chamada (FR-001, FR-002, FR-003). Um repositório
    cuja lista de capacidades vier vazia continua no dict de retorno (com `capabilities == []`) —
    quem chama (evaluate.py) simplesmente não gera avaliação para ele, sem forçar encaixe
    (spec.md Edge Cases)."""
    if not candidates:
        return {}
    prompt = build_prompt(candidates)
    batch = client.generate_structured(
        model=CLASSIFY_MODEL,
        prompt=prompt,
        system_instruction=_SYSTEM_INSTRUCTION,
        response_schema=ClassificationBatch,
    )
    return {result.repo_id: result for result in batch.results}
