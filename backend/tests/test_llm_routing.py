from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.llm import routing


@pytest.mark.asyncio
async def test_fallback_model_is_used_when_primary_fails(monkeypatch):
    settings.llm_fallback_model = "xai/grok-3"
    calls = []

    async def fake_acompletion(**kwargs):
        calls.append(kwargs["model"])
        if kwargs["model"] == "gemini/gemini-2.5-flash":
            raise TimeoutError("primary timed out")
        return SimpleNamespace(id="fallback-response")

    monkeypatch.setattr(routing, "acompletion", fake_acompletion)
    response, selected = await routing.acompletion_with_fallback(
        model="gemini/gemini-2.5-flash",
        messages=[{"role": "user", "content": "hello"}],
    )
    assert response.id == "fallback-response"
    assert selected == "xai/grok-3"
    assert calls == ["gemini/gemini-2.5-flash", "xai/grok-3"]


@pytest.mark.asyncio
async def test_primary_success_skips_fallback(monkeypatch):
    settings.llm_fallback_model = "xai/grok-3"
    calls = []

    async def fake_acompletion(**kwargs):
        calls.append(kwargs["model"])
        return SimpleNamespace(id="primary-response")

    monkeypatch.setattr(routing, "acompletion", fake_acompletion)
    response, selected = await routing.acompletion_with_fallback(
        model="gemini/gemini-2.5-flash",
        messages=[{"role": "user", "content": "hello"}],
    )
    assert response.id == "primary-response"
    assert selected == "gemini/gemini-2.5-flash"
    assert calls == ["gemini/gemini-2.5-flash"]


@pytest.mark.asyncio
async def test_both_provider_failures_raise_clear_error(monkeypatch):
    settings.llm_fallback_model = "xai/grok-3"

    async def fake_acompletion(**kwargs):
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(routing, "acompletion", fake_acompletion)
    with pytest.raises(RuntimeError, match="All configured LLM providers failed"):
        await routing.acompletion_with_fallback(
            model="gemini/gemini-2.5-flash",
            messages=[{"role": "user", "content": "hello"}],
        )
