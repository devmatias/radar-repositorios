"""Rubrica de avaliação: eixo técnico + eixo de negócio -> decisão justificada (etapa 6).

O eixo zero (construir-ou-contratar, CLAUDE.md §3.3) é decisão por capacidade, não por
repositório — fora do escopo desta feature (spec.md FR-005, Assumptions).
"""

from __future__ import annotations

from pydantic import BaseModel

from radar.classify import RepoCandidate, RepoClassification
from radar.llm import SCORE_MODEL, UNTRUSTED_CONTENT_INSTRUCTION, LLMClient, wrap_untrusted_content

_SYSTEM_INSTRUCTION = (
    "Você é um avaliador que aplica a rubrica de um radar de repositórios open source. Para cada "
    "par repositório+capacidade do lote, aplique o eixo técnico (fit, maturidade, "
    "integrabilidade, aderência ao stack Python, custo de operação, qualidade da saída) e o eixo "
    "de negócio (licença, manutenção, bus factor, tração real, lock-in, termo de uso da "
    "plataforma, direitos sobre a saída) e produza uma decisão: 'adotar', 'observar' ou "
    "'rejeitar'. Toda decisão precisa de justificativa escrita; toda rejeição precisa nomear o "
    "critério da rubrica que disparou o bloqueio. Registre alertas (ex.: bus factor 1, "
    "manutenção entre 6 e 12 meses) mesmo quando não resultarem em rejeição.\n\n"
    + UNTRUSTED_CONTENT_INSTRUCTION
)

# research.md §3 de 002-triagem: lista fechada de códigos SPDX bloqueados (CLAUDE.md §3.2).
_LICENSE_BLOCKED_HINT = (
    "Licenças bloqueadas (rejeitar por este critério, citando 'licença incompatível' em "
    "blockers): código SPDX começando com AGPL, igual a BUSL-1.1 ou SSPL-1.0, ou com o segmento "
    "'NC' entre hifens (ex.: CC-BY-NC-4.0). Licença ausente/NOASSERTION não é bloqueio automático."
)


class RepoScore(BaseModel):
    repo_id: int
    capability_slug: str
    decision: str
    reason: str
    tech_notes: str | None = None
    business_notes: str | None = None
    blockers: str | None = None


class ScoringBatch(BaseModel):
    results: list[RepoScore]


def build_prompt(
    items: list[tuple[RepoCandidate, str, RepoClassification]],
    calibration_context: dict[str, list[tuple[str, str]]] | None = None,
) -> str:
    """`items`: (candidato, capacidade a pontuar, classificação) por par repositório+capacidade.
    `calibration_context`: capacidade -> avaliações anteriores já registradas para ela, entre
    repositórios diferentes (FR-009) — usado como contexto, nunca copiado cegamente."""
    parts = [_LICENSE_BLOCKED_HINT, "\nPontue os pares repositório+capacidade a seguir:\n"]
    for candidate, capability_slug, classification in items:
        parts.append(
            f"\n## Repositório {candidate.repo_id} / capacidade '{capability_slug}': "
            f"{candidate.owner}/{candidate.name}"
        )
        parts.append(
            f"Licença (campo estruturado da API do GitHub): "
            f"{candidate.license_spdx or 'desconhecida'}"
        )
        parts.append(
            f"Estrelas: {candidate.stars}, forks: {candidate.forks}, "
            f"último push: {candidate.pushed_at}"
        )
        parts.append(f"Resumo da classificação: {classification.summary}")
        if candidate.license_text:
            parts.append(
                wrap_untrusted_content(f"license:{candidate.repo_id}", candidate.license_text)
            )
        if calibration_context and calibration_context.get(capability_slug):
            parts.append(
                f"\nAvaliações anteriores já registradas para a capacidade '{capability_slug}' "
                "(contexto de calibração, Princípio V):"
            )
            for decision, reason in calibration_context[capability_slug]:
                parts.append(f"- {decision}: {reason}")
    return "\n".join(parts)


def score_batch(
    client: LLMClient,
    items: list[tuple[RepoCandidate, str, RepoClassification]],
    calibration_context: dict[str, list[tuple[str, str]]] | None = None,
) -> dict[tuple[int, str], RepoScore]:
    """Pontua um lote inteiro de pares (repositório, capacidade) numa única chamada (FR-003,
    aplicado também ao scoring). Chave do dict: `(repo_id, capability_slug)`."""
    if not items:
        return {}
    prompt = build_prompt(items, calibration_context)
    batch = client.generate_structured(
        model=SCORE_MODEL,
        prompt=prompt,
        system_instruction=_SYSTEM_INSTRUCTION,
        response_schema=ScoringBatch,
    )
    return {(result.repo_id, result.capability_slug): result for result in batch.results}
