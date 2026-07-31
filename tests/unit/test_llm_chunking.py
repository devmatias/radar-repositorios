"""Unit tests de llm.chunk_by_size — divisão de lotes por tamanho (achado real, 2026-07-30:
um lote com todos os sobreviventes de uma vez pode ultrapassar o limite de contexto de ambos os
provedores, ver evaluate.py e research.md de 003-avaliacao)."""

from __future__ import annotations

from radar.llm import chunk_by_size


def test_chunk_by_size_returns_single_chunk_when_under_limit():
    chunks = chunk_by_size([1, 2, 3], size_fn=lambda x: 10, max_size=100)
    assert chunks == [[1, 2, 3]]


def test_chunk_by_size_splits_when_exceeding_limit():
    # cada item tem tamanho 40; limite 100 -> no maximo 2 itens por lote antes de estourar
    chunks = chunk_by_size([1, 2, 3, 4, 5], size_fn=lambda x: 40, max_size=100)
    assert chunks == [[1, 2], [3, 4], [5]]


def test_chunk_by_size_keeps_oversized_single_item_alone_never_dropped():
    chunks = chunk_by_size([1, 2], size_fn=lambda x: 1000, max_size=100)
    assert chunks == [[1], [2]]


def test_chunk_by_size_empty_input_returns_empty_list():
    assert chunk_by_size([], size_fn=lambda x: 10, max_size=100) == []
