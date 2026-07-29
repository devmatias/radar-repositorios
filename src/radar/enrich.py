"""Enriquecimento (etapa 4, CLAUDE.md §4): README, LICENSE e manifesto de um
repositório sobrevivente, via `raw.githubusercontent.com`, sem clonar (FR-010).

Reaproveita a listagem de `get_root_contents` já obtida pelo filtro heurístico
(research.md §1) — nunca busca a Contents API de novo para o mesmo repositório.
"""

from __future__ import annotations

from dataclasses import dataclass

from radar.github import GitHubClient, fetch_raw

_MANIFEST_FILENAMES = ("pyproject.toml", "package.json")


def _by_name_prefix(contents: list[dict], prefix: str) -> list[dict]:
    return [
        entry
        for entry in contents
        if entry.get("type") == "file" and entry.get("name", "").lower().startswith(prefix)
    ]


def select_readme(contents: list[dict]) -> dict | None:
    """Regras de desempate de research.md §1: `readme.md` exato > primeiro
    arquivo cujo nome comece com 'readme', em ordem alfabética."""
    candidates = _by_name_prefix(contents, "readme")
    if not candidates:
        return None
    for entry in candidates:
        if entry["name"].lower() == "readme.md":
            return entry
    return sorted(candidates, key=lambda entry: entry["name"].lower())[0]


def select_license(contents: list[dict]) -> dict | None:
    """Regras de desempate de research.md §1: `license` exato > `license.md` >
    `license.txt` > primeiro `license`/`licence`, em ordem alfabética."""
    candidates = _by_name_prefix(contents, "license") + _by_name_prefix(contents, "licence")
    if not candidates:
        return None
    by_name = {entry["name"].lower(): entry for entry in candidates}
    for preferred in ("license", "license.md", "license.txt"):
        if preferred in by_name:
            return by_name[preferred]
    return sorted(candidates, key=lambda entry: entry["name"].lower())[0]


def select_manifest(contents: list[dict]) -> dict | None:
    """Correspondência exata de nome — `pyproject.toml` ou `package.json`
    (Assumptions do spec.md restringem o escopo a esses dois)."""
    by_name = {entry.get("name"): entry for entry in contents if entry.get("type") == "file"}
    for filename in _MANIFEST_FILENAMES:
        if filename in by_name:
            return by_name[filename]
    return None


@dataclass(frozen=True)
class EnrichmentResult:
    readme_present: bool
    readme_text: str | None
    license_present: bool
    license_text: str | None
    manifest_filename: str | None
    manifest_present: bool
    manifest_text: str | None


def enrich_repository(client: GitHubClient, contents: list[dict]) -> EnrichmentResult:
    """Baixa README, LICENSE e manifesto de um repositório sobrevivente
    (FR-008). Ausência de LICENSE/manifesto é estado explícito, não erro
    (FR-009) — README sempre presente aqui, pois um repositório sem README já
    foi descartado pelo filtro heurístico antes de chegar a esta função."""
    readme_entry = select_readme(contents)
    license_entry = select_license(contents)
    manifest_entry = select_manifest(contents)

    readme_text = fetch_raw(client, readme_entry["download_url"]) if readme_entry else None
    license_text = fetch_raw(client, license_entry["download_url"]) if license_entry else None
    manifest_text = fetch_raw(client, manifest_entry["download_url"]) if manifest_entry else None

    return EnrichmentResult(
        readme_present=readme_entry is not None,
        readme_text=readme_text,
        license_present=license_entry is not None,
        license_text=license_text,
        manifest_filename=manifest_entry["name"] if manifest_entry else None,
        manifest_present=manifest_entry is not None,
        manifest_text=manifest_text,
    )
