"""Google Gemini."""

import asyncio
import logging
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
    def __init__(
        self, api_key: str, model: str, *, timeout_seconds: float = 60, http_client: Any = None
    ) -> None:
        self.model = model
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
        for attempt in range(1, _ATTEMPTS + 1):
            started = False
            try:
                async for item in self._once(contents, config):
                    started = True
                    yield item
                return
            except errors.APIError as exc:
                retryable = exc.code in (429, 500, 502, 503, 504)
                log.warning("model error", extra={"status": exc.code, "attempt": attempt})
                # Text already shown to the user cannot be taken back, so no retry after it starts.
                if started or not retryable or attempt == _ATTEMPTS:
                    raise ProviderError(f"Gemini error {exc.code}", retryable=retryable) from exc
            except (TimeoutError, OSError) as exc:
                raise ProviderError("Gemini could not be reached", retryable=True) from exc
            except Exception as exc:
                if not type(exc).__module__.startswith("httpx"):
                    raise
                raise ProviderError("Gemini could not be reached", retryable=True) from exc
            await asyncio.sleep(2**attempt)

    async def _once(
        self, contents: Any, config: types.GenerateContentConfig
    ) -> AsyncIterator[str | ModelTurn]:
        parts: list[types.Part] = []
        usage = Usage()
        stream = await self._client.aio.models.generate_content_stream(
            model=self.model, contents=contents, config=config
        )
        async for chunk in stream:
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
        )
