"""Fichas .md e radar consolidado — materialização em disco das avaliações vigentes (etapas 8-9,
CLAUDE.md §4). Formato fixo já descrito em CLAUDE.md §7 e detalhado em spec.md (FR-005/FR-006).
"""

from __future__ import annotations

from radar.store import Evaluation, PublicationRepo


def render_ficha(
    repo: PublicationRepo,
    evaluation: Evaluation,
    capability_slug: str,
    *,
    consolidated_from: list[str] | None = None,
    suspected_duplicates: list[str] | None = None,
) -> str:
    """Cabeçalho fixo (FR-005) + corpo estruturado (FR-006). `evaluations` não separa "o que faz"
    de "como integra" de "o que custa operar" em colunas próprias — os três vêm juntos de
    `tech_notes` (o eixo técnico do scoring, 003-avaliacao, já cobre essas três perguntas no texto
    que escreve); `blockers`/`business_notes` cobrem bloqueios e alertas; `reason` é o veredito."""
    lines = [
        f"# {repo.owner}/{repo.name}",
        "",
        f"- **Repositório**: {repo.owner}/{repo.name}",
        f"- **URL**: {repo.url}",
        f"- **Capacidade**: {capability_slug}",
        f"- **Decisão**: {evaluation.decision}",
        f"- **Licença**: {repo.license_spdx or 'desconhecida'}",
        f"- **Última coleta**: {repo.collected_at}",
        "",
    ]

    if consolidated_from:
        lines.append(f"> Consolida os forks: {', '.join(consolidated_from)}.")
        lines.append("")
    if suspected_duplicates:
        lines.append(
            "> Possível duplicata (nome parecido, sem relação de fork confirmada): "
            f"{', '.join(suspected_duplicates)}."
        )
        lines.append("")

    lines.append("## O que faz, como integra e o que custa operar")
    lines.append("")
    lines.append(evaluation.tech_notes or evaluation.reason)
    lines.append("")

    lines.append("## Bloqueios e alertas")
    lines.append("")
    lines.append(evaluation.blockers or evaluation.business_notes or "Nenhum registrado.")
    lines.append("")

    lines.append("## Veredito")
    lines.append("")
    lines.append(evaluation.reason)
    lines.append("")

    return "\n".join(lines)


def render_radar(
    adopted_by_capability: dict[str, list[tuple[PublicationRepo, Evaluation]]],
) -> str:
    """Agrega por capacidade os repositórios com `decision == 'adotar'` vigente (FR-007)."""
    lines = ["# Radar de Repositórios — consolidado", ""]
    for capability_slug in sorted(adopted_by_capability):
        entries = adopted_by_capability[capability_slug]
        lines.append(f"## {capability_slug}")
        lines.append("")
        for repo, evaluation in sorted(entries, key=lambda pair: (pair[0].owner, pair[0].name)):
            lines.append(f"- [{repo.owner}/{repo.name}]({repo.url}) — {evaluation.reason}")
        lines.append("")
    return "\n".join(lines)
