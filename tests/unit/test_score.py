"""Unit tests de score.py: prompt inclui a dica de licença bloqueada, e o parsing da resposta
produz decisão + blockers corretamente (T010, US2)."""

from __future__ import annotations

from unittest.mock import MagicMock

from radar.classify import RepoCandidate, RepoClassification
from radar.score import RepoScore, ScoringBatch, build_prompt, score_batch


def _candidate(**overrides):
    defaults = dict(
        repo_id=1,
        owner="acme",
        name="agpl-repo",
        description="repo com licenca bloqueada",
        license_spdx="AGPL-3.0-only",
        stars=5,
        forks=1,
        pushed_at="2026-07-01T00:00:00Z",
        readme_text="# agpl-repo",
        license_text="GNU AFFERO GENERAL PUBLIC LICENSE",
        manifest_text=None,
    )
    defaults.update(overrides)
    return RepoCandidate(**defaults)


def _classification(**overrides):
    defaults = dict(repo_id=1, capabilities=["audio"], summary="ferramenta de audio")
    defaults.update(overrides)
    return RepoClassification(**defaults)


def test_build_prompt_includes_blocked_license_hint():
    prompt = build_prompt([(_candidate(), "audio", _classification())])
    assert "AGPL" in prompt
    assert "BUSL-1.1" in prompt


def test_build_prompt_includes_calibration_context_when_present():
    prompt = build_prompt(
        [(_candidate(), "audio", _classification())],
        calibration_context={"audio": [("rejeitar", "licença non-commercial")]},
    )
    assert "licença non-commercial" in prompt
    assert "contexto de calibração" in prompt.lower()


def test_build_prompt_omits_calibration_section_when_absent():
    prompt = build_prompt([(_candidate(), "audio", _classification())], calibration_context={})
    assert "contexto de calibração" not in prompt.lower()


def test_score_batch_parses_rejected_decision_with_blockers():
    client = MagicMock()
    client.generate_structured.return_value = ScoringBatch(
        results=[
            RepoScore(
                repo_id=1,
                capability_slug="audio",
                decision="rejeitar",
                reason="licença incompatível com uso comercial",
                blockers="licença AGPL-3.0-only",
            )
        ]
    )
    result = score_batch(client, [(_candidate(), "audio", _classification())])

    scored = result[(1, "audio")]
    assert scored.decision == "rejeitar"
    assert "AGPL" in scored.blockers


def test_score_batch_returns_empty_dict_for_no_items():
    client = MagicMock()
    assert score_batch(client, []) == {}
    client.generate_structured.assert_not_called()
