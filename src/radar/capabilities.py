"""Mapa das 12 capacidades da Camada B e seus termos de busca iniciais.

Fonte única: CLAUDE.md secao 2. Nao duplicar esta lista em outro arquivo —
qualquer mudanca nos termos de busca deve ser feita em CLAUDE.md primeiro.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Capability:
    slug: str
    name: str
    search_terms: tuple[str, ...]


CAPABILITIES: tuple[Capability, ...] = (
    Capability(
        "pauta",
        "Pauta e ideação",
        ("trend analysis", "content ideation", "youtube trends api", "topic research agent"),
    ),
    Capability(
        "pesquisa",
        "Pesquisa e checagem",
        ("research agent", "web research llm", "citation", "fact check llm", "deep research"),
    ),
    Capability(
        "roteiro",
        "Roteiro",
        ("script generation", "video script llm", "storyboard generator", "screenplay ai"),
    ),
    Capability(
        "audio",
        "Voz e áudio",
        (
            "text to speech",
            "tts portuguese",
            "voice cloning",
            "speech synthesis",
            "audio dubbing",
            "music generation",
        ),
    ),
    Capability(
        "video",
        "Vídeo",
        (
            "text to video",
            "video generation",
            "programmatic video editing",
            "moviepy",
            "lipsync",
            "talking head",
            "remotion",
        ),
    ),
    Capability(
        "arte",
        "Arte estática",
        ("thumbnail generator", "image generation", "social media image", "carousel generator"),
    ),
    Capability(
        "legenda",
        "Legenda e localização",
        ("speech to text", "whisper", "subtitle generator", "srt burn in", "video translation"),
    ),
    Capability(
        "publicacao",
        "Publicação",
        (
            "social media scheduler",
            "youtube upload api",
            "tiktok api",
            "instagram graph api",
            "crossposting",
        ),
    ),
    Capability(
        "metricas",
        "Métricas e realimentação",
        ("social media analytics", "youtube analytics api", "engagement tracking"),
    ),
    Capability(
        "orquestracao",
        "Orquestração",
        (
            "agent orchestration",
            "workflow engine",
            "langgraph",
            "durable execution",
            "human in the loop",
        ),
    ),
    Capability(
        "observabilidade",
        "Observabilidade e custo",
        ("llm observability", "llm tracing", "token cost tracking", "opentelemetry llm"),
    ),
    Capability(
        "ativos",
        "Ativos e identidade",
        ("digital asset management", "media asset pipeline", "brand kit", "prompt versioning"),
    ),
)

CAPABILITIES_BY_SLUG: dict[str, Capability] = {c.slug: c for c in CAPABILITIES}


def get_capability(slug: str) -> Capability:
    """Retorna a capacidade pelo slug ou levanta KeyError com mensagem clara."""
    try:
        return CAPABILITIES_BY_SLUG[slug]
    except KeyError:
        valid = ", ".join(sorted(CAPABILITIES_BY_SLUG))
        raise KeyError(f"capacidade desconhecida: {slug!r}. Valores válidos: {valid}") from None
