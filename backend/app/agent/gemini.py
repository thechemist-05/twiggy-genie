"""Google Gemini."""

import asyncio
import logging
import re
import time
from collections.abc import AsyncIterator, Sequence
from typing import Any

from google import genai
from google.genai import errors, types

from app.agent.provider import (
    ModelTurn,
    ProviderError,
    ToolCall,
    ToolSpec,
    ToolTurn,
    Turn,
    Usage,
    UserTurn,
)

log = logging.getLogger(__name__)
_ATTEMPTS = 3
_REST_SECONDS = 120


def _explain(exc: Exception) -> tuple[str, bool]:
    """What went wrong, and whether it may work a little later or with another model."""
    if isinstance(exc, errors.APIError):
        return f"Gemini error {exc.code}", exc.code in (429, 500, 502, 503, 504)
    if isinstance(exc, TimeoutError | OSError) or type(exc).__module__.startswith("httpx"):
        return "Gemini could not be reached in time", True
    raise exc


def _rest_seconds(exc: Exception) -> float:
    """Google says how long a used-up limit lasts. A daily limit is checked again every hour."""
    found = re.search(r"'retryDelay': '(\d+)", str(getattr(exc, "details", "")))
    return min(max(int(found[1]), _REST_SECONDS), 3600) if found else _REST_SECONDS


async def _from[T](first: T | None, rest: AsyncIterator[T]) -> AsyncIterator[T]:
    if first is not None:
        yield first
        async for item in rest:
            yield item


def _content(turn: Turn) -> types.Content:
    if isinstance(turn, UserTurn):
        return types.Content(role="user", parts=[types.Part(text=turn.text)])
    if isinstance(turn, ToolTurn):
        return types.Content(
            role="user",
            parts=[
                types.Part(
                    function_response=types.FunctionResponse(
                        id=result.call.id, name=result.call.name, response=result.content
                    )
                )
                for result in turn.results
            ],
        )
    if isinstance(turn.native, types.Content):
        return turn.native
    return types.Content(role="model", parts=[types.Part(text=turn.text)])


def _usage(metadata: types.GenerateContentResponseUsageMetadata | None) -> Usage:
    if metadata is None:
        return Usage()
    return Usage(
        input_tokens=metadata.prompt_token_count or 0,
        cached_tokens=metadata.cached_content_token_count or 0,
        output_tokens=(metadata.candidates_token_count or 0) + (metadata.thoughts_token_count or 0),
    )


class GeminiProvider:
    """Uses `model`, or one of `fallback_models` while it is overloaded, over its limit or slow."""

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        fallback_models: Sequence[str] = (),
        timeout_seconds: float = 60,
        first_reply_seconds: float = 10,
        seed: int | None = None,
        http_client: Any = None,
    ) -> None:
        self.model = model
        self._models = (model, *fallback_models)
        self._resting_until: dict[str, float] = {}
        self._first_reply_seconds = first_reply_seconds
        self._seed = seed
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=int(timeout_seconds * 1000), httpx_async_client=http_client
            ),
        )

    async def stream(
        self, system: str, turns: Sequence[Turn], tools: Sequence[ToolSpec]
    ) -> AsyncIterator[str | ModelTurn]:
        config = types.GenerateContentConfig(
            seed=self._seed,
            system_instruction=system,
            tools=[
                types.Tool(
                    function_declarations=[
                        types.FunctionDeclaration(
                            name=t.name,
                            description=t.description,
                            parameters_json_schema=t.input_schema,
                        )
                        for t in tools
                    ]
                )
            ],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
        )
        contents: Any = [_content(turn) for turn in turns]
        now = time.monotonic()
        # In the configured order, except that a model that failed lately comes after those that did
        # not. If all have failed, the one that failed longest ago is first.
        models = sorted(self._models, key=lambda m: max(self._resting_until.get(m, 0) - now, 0))
        attempts = max(_ATTEMPTS, len(models) + 1)
        for attempt in range(1, attempts + 1):
            model = models[(attempt - 1) % len(models)]
            started = False
            try:
                async for item in self._once(model, contents, config):
                    started = True
                    yield item
                self._resting_until.pop(model, None)
                return
            except Exception as exc:
                problem, retryable = _explain(exc)
                log.warning("model error", extra={"model": model, "reason": problem})
                if retryable:
                    self._resting_until[model] = time.monotonic() + _rest_seconds(exc)
                # Text already shown to the user cannot be taken back, so no retry after it starts.
                if started or not retryable or attempt == attempts:
                    raise ProviderError(problem, retryable=retryable) from exc
            if attempt >= len(models):  # every model has been tried, so give them a moment
                await asyncio.sleep(2 ** (attempt - len(models) + 1))

    async def _once(
        self, model: str, contents: Any, config: types.GenerateContentConfig
    ) -> AsyncIterator[str | ModelTurn]:
        parts: list[types.Part] = []
        usage = Usage()
        async with asyncio.timeout(self._first_reply_seconds) as limit:
            stream = await self._client.aio.models.generate_content_stream(
                model=model, contents=contents, config=config
            )
            chunks = aiter(stream)
            first = await anext(chunks, None)
            limit.reschedule(None)
        async for chunk in _from(first, chunks):
            if chunk.usage_metadata:
                usage = _usage(chunk.usage_metadata)  # each chunk repeats the running total
            content = chunk.candidates[0].content if chunk.candidates else None
            for part in (content.parts if content else None) or []:
                parts.append(part)
                if part.text and not part.thought:
                    yield part.text
        calls = tuple(
            ToolCall(
                name=p.function_call.name or "",
                arguments=dict(p.function_call.args or {}),
                id=p.function_call.id,
            )
            for p in parts
            if p.function_call
        )
        yield ModelTurn(
            text="".join(p.text for p in parts if p.text and not p.thought),
            calls=calls,
            usage=usage,
            native=types.Content(role="model", parts=parts),
            model=model,
        )
