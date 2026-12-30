from __future__ import annotations

import logging
from typing import Any

from litellm import acompletion

from app.core.config import settings

logger = logging.getLogger(__name__)


async def acompletion_with_fallback(*, model: str, **kwargs: Any) -> tuple[Any, str]:
    """Try the primary LiteLLM model, then one configured fallback."""
    fallback = settings.llm_fallback_model
    if not fallback:
        raise RuntimeError("LLM_FALLBACK_MODEL is not configured")

    models = [model] if fallback == model else [model, fallback]
    last_error: Exception | None = None
    for index, selected_model in enumerate(models):
        try:
            response = await acompletion(
                model=selected_model,
                timeout=settings.llm_request_timeout_seconds,
                num_retries=0,
                **kwargs,
            )
            if index:
                logger.warning("LLM fallback succeeded (model=%s)", selected_model)
            return response, selected_model
        except Exception as exc:
            last_error = exc
            logger.exception(
                "LLM provider failed (model=%s, attempt=%s/%s)",
                selected_model, index + 1, len(models),
            )

    raise RuntimeError(
        f"All configured LLM providers failed (primary={models[0]}, fallback={models[-1]})."
    ) from last_error
