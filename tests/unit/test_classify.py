"""Unit tests de classify.py: delimitação de conteúdo de terceiros (T004) e parsing da resposta
estruturada em lote, incluindo capacidades vazias (T007)."""

from __future__ import annotations

from unittest.mock import MagicMock

from radar.classify import _SYSTEM_INSTRUCTION as SYSTEM_INSTRUCTION
from radar.classify import (
    ClassificationBatch,
    RepoCandidate,
    RepoClassification,
    build_prompt,
    candidate_content_size,
    classify_batch,
)


def _candidate(**overrides):
    defaults = dict(
        repo_id=1,
        owner="acme",
        name="speech-kit",
        description="TTS toolkit",
        license_spdx="MIT",
        stars=120,
        forks=10,
        pushed_at="2026-07-01T00:00:00Z",
        readme_text="# speech-kit\numa ferramenta de TTS",
        license_text="MIT License",
        manifest_text='{"name": "speech-kit"}',
    )
    defaults.update(overrides)
    return RepoCandidate(**defaults)


def test_build_prompt_delimits_third_party_content():
    prompt = build_prompt([_candidate()])
    assert '<conteudo_de_terceiros origem="readme:1">' in prompt
    assert "# speech-kit" in prompt
    assert "</conteudo_de_terceiros>" in prompt
    assert '<conteudo_de_terceiros origem="license:1">' in prompt
    assert '<conteudo_de_terceiros origem="manifest:1">' in prompt


def test_build_prompt_omits_tags_for_absent_content():
    candidate = _candidate(license_text=None, manifest_text=None)
    prompt = build_prompt([candidate])
    assert "license:1" not in prompt
    assert "manifest:1" not in prompt


def test_build_prompt_marks_api_description_as_not_third_party():
    prompt = build_prompt([_candidate()])
    assert "não é conteúdo de terceiros" in prompt


def test_classify_batch_returns_empty_dict_for_no_candidates():
    client = MagicMock()
    assert classify_batch(client, []) == {}
    client.generate_structured.assert_not_called()


def test_classify_batch_parses_response_into_dict_by_repo_id():
    client = MagicMock()
    client.generate_structured.return_value = ClassificationBatch(
        results=[
            RepoClassification(repo_id=1, capabilities=["audio"], summary="TTS toolkit"),
            RepoClassification(repo_id=2, capabilities=["video", "arte"], summary="video editor"),
        ]
    )
    result = classify_batch(
        client, [_candidate(repo_id=1), _candidate(repo_id=2, name="video-kit")]
    )

    assert result[1].capabilities == ["audio"]
    assert result[2].capabilities == ["video", "arte"]
    client.generate_structured.assert_called_once()


def test_classify_batch_keeps_repo_with_empty_capabilities():
    """Edge case do spec.md: repositório que não se encaixa em nenhuma capacidade não é forçado
    a ter uma — fica no resultado com lista vazia, para o chamador decidir não avaliar."""
    client = MagicMock()
    client.generate_structured.return_value = ClassificationBatch(
        results=[RepoClassification(repo_id=1, capabilities=[], summary="não é relevante")]
    )
    result = classify_batch(client, [_candidate(repo_id=1)])

    assert result[1].capabilities == []


def test_system_instruction_lists_every_valid_slug():
    """FR-001 exige classificar nas 12 capacidades de CLAUDE.md §2 — sem listar os slugs
    explicitamente no prompt, o modelo tende a devolver texto livre (achado real, 2026-07-30)."""
    for slug in ("pauta", "pesquisa", "roteiro", "audio", "video", "arte", "legenda",
                 "publicacao", "metricas", "orquestracao", "observabilidade", "ativos"):
        assert slug in SYSTEM_INSTRUCTION


def test_classify_batch_drops_hallucinated_capability_slugs():
    """Defesa em profundidade: mesmo se o modelo ignorar a instrução e devolver texto livre em
    vez de um slug válido, classify_batch descarta em vez de propagar capacidade inexistente."""
    client = MagicMock()
    client.generate_structured.return_value = ClassificationBatch(
        results=[
            RepoClassification(
                repo_id=1,
                capabilities=["audio", "Transcrição de Áudio (ASR)", "nao-existe"],
                summary="TTS toolkit",
            )
        ]
    )
    result = classify_batch(client, [_candidate(repo_id=1)])

    assert result[1].capabilities == ["audio"]


def test_candidate_content_size_sums_third_party_text_lengths():
    candidate = _candidate(
        readme_text="a" * 10, license_text="b" * 5, manifest_text="c" * 3, description="ignorado"
    )
    assert candidate_content_size(candidate) == 18


def test_candidate_content_size_handles_absent_content():
    candidate = _candidate(readme_text=None, license_text=None, manifest_text=None)
    assert candidate_content_size(candidate) == 0
