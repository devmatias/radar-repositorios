"""Unit tests de llm.py: cadeia de fallback Gemini -> OpenRouter (T005, FR-004)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from pydantic import BaseModel

from radar.llm import FallbackExhaustedError, LLMClient, MissingLLMKeyError


class _Schema(BaseModel):
    valor: str


def test_missing_gemini_key_fails_immediately(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(MissingLLMKeyError):
        LLMClient(gemini_api_key=None)


def test_generate_structured_uses_gemini_when_it_succeeds():
    client = LLMClient(gemini_api_key="fake-gemini-key", openrouter_api_key="fake-openrouter-key")
    with (
        patch.object(client, "_generate_gemini", return_value=_Schema(valor="ok")) as mock_gemini,
        patch.object(client, "_generate_fallback") as mock_fallback,
    ):
        result = client.generate_structured(
            model="gemini-3.5-flash-lite",
            prompt="p",
            system_instruction="s",
            response_schema=_Schema,
        )

    assert result.valor == "ok"
    mock_gemini.assert_called_once()
    mock_fallback.assert_not_called()


def test_generate_structured_falls_back_when_gemini_fails():
    client = LLMClient(gemini_api_key="fake-gemini-key", openrouter_api_key="fake-openrouter-key")
    with (
        patch.object(client, "_generate_gemini", side_effect=RuntimeError("cota esgotada")),
        patch.object(
            client, "_generate_fallback", return_value=_Schema(valor="fallback-ok")
        ) as mock_fb,
    ):
        result = client.generate_structured(
            model="gemini-3.5-flash-lite",
            prompt="p",
            system_instruction="s",
            response_schema=_Schema,
        )

    assert result.valor == "fallback-ok"
    mock_fb.assert_called_once()


def test_generate_structured_raises_when_both_fail():
    client = LLMClient(gemini_api_key="fake-gemini-key", openrouter_api_key="fake-openrouter-key")
    with (
        patch.object(client, "_generate_gemini", side_effect=RuntimeError("gemini caiu")),
        patch.object(client, "_generate_fallback", side_effect=RuntimeError("openrouter caiu")),
    ):
        with pytest.raises(FallbackExhaustedError):
            client.generate_structured(
                model="gemini-3.5-flash-lite",
                prompt="p",
                system_instruction="s",
                response_schema=_Schema,
            )


def test_fallback_without_openrouter_key_raises_missing_key():
    client = LLMClient(gemini_api_key="fake-gemini-key", openrouter_api_key=None)
    with pytest.raises(MissingLLMKeyError):
        client._generate_fallback(prompt="p", system_instruction="s", response_schema=_Schema)


def test_generate_gemini_calls_real_sdk_and_returns_parsed(monkeypatch):
    """Cobre o corpo real de _generate_gemini — mocka o SDK subjacente (self._gemini), não o
    método wrapper, para exercitar de fato a montagem da chamada."""
    client = LLMClient(gemini_api_key="fake-gemini-key")
    fake_response = MagicMock()
    fake_response.parsed = _Schema(valor="do-sdk")
    client._gemini.models.generate_content = MagicMock(return_value=fake_response)

    result = client._generate_gemini(
        model="gemini-3.5-flash-lite",
        prompt="prompt de teste",
        system_instruction="sistema",
        response_schema=_Schema,
    )

    assert result.valor == "do-sdk"
    call_kwargs = client._gemini.models.generate_content.call_args.kwargs
    assert call_kwargs["model"] == "gemini-3.5-flash-lite"
    assert call_kwargs["contents"] == "prompt de teste"
    assert call_kwargs["config"].system_instruction == "sistema"
    assert call_kwargs["config"].response_schema is _Schema


def test_generate_fallback_calls_real_sdk_and_parses_json(monkeypatch):
    """Cobre o corpo real de _generate_fallback — mocka o SDK subjacente (self._openrouter)."""
    client = LLMClient(gemini_api_key="fake-gemini-key", openrouter_api_key="fake-openrouter-key")
    fake_message = MagicMock()
    fake_message.content = '{"valor": "do-fallback"}'
    fake_choice = MagicMock()
    fake_choice.message = fake_message
    fake_completion = MagicMock()
    fake_completion.choices = [fake_choice]
    client._openrouter.chat.completions.create = MagicMock(return_value=fake_completion)

    result = client._generate_fallback(
        prompt="prompt", system_instruction="sistema", response_schema=_Schema
    )

    assert result.valor == "do-fallback"
    call_kwargs = client._openrouter.chat.completions.create.call_args.kwargs
    assert call_kwargs["response_format"] == {"type": "json_object"}
    assert call_kwargs["messages"][1] == {"role": "user", "content": "prompt"}
