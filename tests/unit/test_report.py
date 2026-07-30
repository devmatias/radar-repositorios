"""Unit tests de report.py: cabeçalho fixo, corpo estruturado, e o caso de notas ausentes
(T008); radar consolidado (parte de T013's cobertura direta)."""

from __future__ import annotations

from radar.report import render_ficha, render_radar
from radar.store import Evaluation, PublicationRepo


def _repo(**overrides):
    defaults = dict(
        repo_id=1,
        owner="acme",
        name="speech-kit",
        url="https://github.com/acme/speech-kit",
        license_spdx="MIT",
        stars=120,
        pushed_at="2026-07-01T00:00:00Z",
        collected_at="2026-07-15T00:00:00Z",
    )
    defaults.update(overrides)
    return PublicationRepo(**defaults)


def _evaluation(**overrides):
    defaults = dict(
        decision="adotar",
        reason="fit alto, sem bloqueios",
        tech_notes="Ferramenta de TTS, integra via CLI, roda local sem GPU.",
        business_notes="Mantido por um único desenvolvedor (bus factor 1).",
        blockers=None,
        evaluated_at="2026-07-29T00:00:00Z",
        expires_at="2026-10-27T00:00:00Z",
        pushed_at_snapshot="2026-07-01T00:00:00Z",
        archived_snapshot=False,
        license_snapshot="MIT",
    )
    defaults.update(overrides)
    return Evaluation(**defaults)


def test_ficha_header_has_all_six_fixed_fields():
    content = render_ficha(_repo(), _evaluation(), "audio")
    assert "**Repositório**: acme/speech-kit" in content
    assert "**URL**: https://github.com/acme/speech-kit" in content
    assert "**Capacidade**: audio" in content
    assert "**Decisão**: adotar" in content
    assert "**Licença**: MIT" in content
    assert "**Última coleta**: 2026-07-15T00:00:00Z" in content


def test_ficha_body_has_five_sections_worth_of_content():
    content = render_ficha(_repo(), _evaluation(), "audio")
    assert "Ferramenta de TTS" in content
    assert "Mantido por um único desenvolvedor" in content
    assert "fit alto, sem bloqueios" in content


def test_ficha_uses_reason_as_fallback_when_tech_notes_missing():
    evaluation = _evaluation(tech_notes=None, business_notes=None, blockers=None)
    content = render_ficha(_repo(), evaluation, "audio")
    assert "fit alto, sem bloqueios" in content
    assert "Nenhum registrado." in content


def test_ficha_shows_unknown_license_explicitly():
    content = render_ficha(_repo(license_spdx=None), _evaluation(), "audio")
    assert "**Licença**: desconhecida" in content


def test_ficha_includes_consolidated_from_note():
    content = render_ficha(_repo(), _evaluation(), "audio", consolidated_from=["acme/old-fork"])
    assert "Consolida os forks: acme/old-fork" in content


def test_ficha_includes_suspected_duplicate_note():
    content = render_ficha(
        _repo(), _evaluation(), "audio", suspected_duplicates=["other/speech-kit"]
    )
    assert "Possível duplicata" in content
    assert "other/speech-kit" in content


def test_radar_groups_by_capability_and_omits_non_adopted():
    adopted = {
        "audio": [(_repo(), _evaluation())],
        "video": [(_repo(repo_id=2, owner="acme", name="video-tool"), _evaluation())],
    }
    content = render_radar(adopted)
    assert "## audio" in content
    assert "## video" in content
    assert "acme/speech-kit" in content
    assert "acme/video-tool" in content


def test_radar_empty_when_nothing_adopted():
    content = render_radar({})
    assert "# Radar de Repositórios" in content
