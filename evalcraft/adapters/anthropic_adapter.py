"""Anthropic SDK adapter — auto-captures LLM calls into evalcraft spans.

Monkey-patches ``anthropic.resources.messages.Messages`` so every call to
``client.messages.create()`` (sync or async) is automatically recorded into
the active :class:`~evalcraft.capture.recorder.CaptureContext`.

Usage::

    from evalcraft.adapters import AnthropicAdapter
    from evalcraft import CaptureContext
    import anthropic

    client = anthropic.Anthropic()

    with CaptureContext(name="weather_test") as ctx:
        with AnthropicAdapter():
            response = client.messages.create(
                model="claude-3-5-sonnet-20241022",
                max_tokens=1024,
                messages=[{"role": "user", "content": "What's the weather?"}],
            )

    cassette = ctx.cassette
    print(cassette.total_tokens, cassette.total_cost_usd)

The adapter works with any Anthropic client instance because it patches the
class-level method rather than a specific client instance.

Thread / async safety: the adapter is NOT reentrant — don't nest two
``AnthropicAdapter`` context managers.  It restores the original methods on
exit even if an exception is raised.
"""

from __future__ import annotations

import time
from typing import Any

from evalcraft.capture.recorder import get_active_context
from evalcraft.core.models import Span, SpanKind
from evalcraft.core.pricing import (
    ANTHROPIC_CACHE_READ,
    ANTHROPIC_CACHE_WRITE,
    PriceTable,
    resolve_price,
)
from evalcraft.core.reasoning import REASONING_METADATA_KEY
from evalcraft.core.tool_defs import request_metadata
from evalcraft.playback.canonical import recording_metadata
from evalcraft.playback.registry import was_played_back

# ---------------------------------------------------------------------------
# Pricing table — approximate cost per 1 M tokens (input_usd, output_usd).
# Prices reflect Anthropic's public rates as of early 2026; update as needed.
# ---------------------------------------------------------------------------
_MODEL_PRICING: PriceTable = {
    # Entries are (input, output) USD per million tokens, optionally followed by
    # the cache-read and cache-write multipliers when they differ from the
    # Anthropic defaults (0.1x / 1.25x). Verified against Anthropic's pricing
    # page on 2026-12-02. An id also covers its dated snapshots.
    # Claude 5.x
    "claude-fable-5-2": (8.00, 40.00, 0.025, 1.25),
    "claude-mythos-5-2": (8.00, 40.00, 0.025, 1.25),
    "claude-fable-5-1": (10.00, 50.00, 0.025, 1.25),
    "claude-mythos-5-1": (10.00, 50.00, 0.025, 1.25),
    "claude-fable-5": (10.00, 50.00),
    "claude-mythos-5": (10.00, 50.00),
    "claude-opus-5-5": (4.00, 20.00, 0.05, 1.25),
    "claude-opus-5": (5.00, 25.00),
    "claude-sonnet-5-5": (2.00, 10.00, 0.05, 1.25),
    "claude-sonnet-5": (2.00, 10.00),
    # Haiku 5.5 is priced 5x for prompts over 100,000 tokens. This table has no
    # per-request tiers, so those long prompts are under-counted here.
    "claude-haiku-5-5": (0.10, 0.50),
    # Claude 4.x
    "claude-opus-4-8": (5.00, 25.00),
    "claude-opus-4-7": (5.00, 25.00),
    "claude-opus-4-6": (5.00, 25.00),
    "claude-opus-4-5": (5.00, 25.00),
    "claude-opus-4-1": (15.00, 75.00),
    "claude-opus-4-0": (15.00, 75.00),
    "claude-opus-4-20250514": (15.00, 75.00),
    "claude-sonnet-4-6": (3.00, 15.00),
    "claude-sonnet-4-5": (3.00, 15.00),
    "claude-sonnet-4-20250514": (3.00, 15.00),
    "claude-sonnet-4-0": (3.00, 15.00),
    "claude-haiku-4-5": (1.00, 5.00),
    # Claude 3.7 / 3.5
    "claude-3-7-sonnet-20250219": (3.00, 15.00),
    "claude-3-5-sonnet-20241022": (3.00, 15.00),
    "claude-3-5-sonnet-20240620": (3.00, 15.00),
    "claude-3-5-haiku-20241022": (0.80, 4.00),
    # Claude 3
    "claude-3-opus-20240229": (15.00, 75.00),
    "claude-3-sonnet-20240229": (3.00, 15.00),
    "claude-3-haiku-20240307": (0.25, 1.25),
    # Claude 2
    "claude-2.1": (8.00, 24.00),
    "claude-2.0": (8.00, 24.00),
    # Claude Instant
    "claude-instant-1.2": (0.80, 2.40),
}

_UNKNOWN_MODEL = "unknown"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _estimate_cost(
    model: str,
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
) -> float | None:
    """Return an estimated USD cost or *None* if the model is not in the table.

    Cache tiers are priced separately: Anthropic bills cache reads at 0.1x input
    and 5-minute cache writes at 1.25x. Pricing them as ordinary input would
    overstate a cache-heavy agent loop by up to an order of magnitude.
    """
    price = resolve_price(model, _MODEL_PRICING, ANTHROPIC_CACHE_READ, ANTHROPIC_CACHE_WRITE)
    if price is None:
        return None
    return price.cost(input_tokens, output_tokens, cache_read_tokens, cache_write_tokens)


def _int_or_zero(value: Any) -> int:
    """Coerce a usage attribute to a plain int, defaulting to 0.

    SDK usage objects vary across versions and users routinely mock them in
    their own tests; anything that is not a real int (``None``, a ``MagicMock``,
    a nested object) must not leak into a cassette as a token count.
    """
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _messages_to_str(messages: list[dict[str, Any]]) -> str:
    """Flatten an Anthropic ``messages`` list into a single readable string."""
    parts: list[str] = []
    for msg in messages:
        role = msg.get("role", "unknown")
        content = msg.get("content", "")
        if isinstance(content, list):
            # Multi-modal content blocks — extract text parts only.
            text_parts = [
                block.get("text", "") if isinstance(block, dict) else str(block)
                for block in content
                if not isinstance(block, dict) or block.get("type") == "text"
            ]
            content = " ".join(text_parts)
        parts.append(f"{role}: {content}")
    return "\n".join(parts)


def _response_to_str(response: Any) -> str:
    """Extract assistant text (and any tool-use summaries) from a Message response."""
    try:
        content_blocks = response.content
        if not content_blocks:
            return ""
        parts: list[str] = []
        for block in content_blocks:
            block_type = getattr(block, "type", None)
            if block_type == "text":
                parts.append(getattr(block, "text", ""))
            elif block_type == "tool_use":
                name = getattr(block, "name", "")
                tool_input = getattr(block, "input", {})
                parts.append(f"[tool_use:{name}({tool_input})]")
        return " ".join(parts).strip()
    except (AttributeError, TypeError):
        return str(response)


def _extract_reasoning_blocks(response: Any) -> list[dict[str, Any]]:
    """Capture opaque reasoning blocks verbatim from a Message response.

    Extended-thinking responses carry ``thinking`` blocks with a cryptographic
    ``signature`` (and ``redacted_thinking`` blocks holding opaque ``data``).
    The API requires these to be passed back **unmodified** on subsequent turns,
    so a cassette that drops them cannot be replayed faithfully — the turn is
    rejected or silently degraded. They are preserved verbatim rather than
    stringified into the output text, which would corrupt output assertions.
    """
    blocks: list[dict[str, Any]] = []
    try:
        for block in response.content or []:
            block_type = getattr(block, "type", None)
            if block_type == "thinking":
                blocks.append({
                    "type": "thinking",
                    "thinking": getattr(block, "thinking", ""),
                    "signature": getattr(block, "signature", ""),
                })
            elif block_type == "redacted_thinking":
                blocks.append({
                    "type": "redacted_thinking",
                    "data": getattr(block, "data", ""),
                })
    except (AttributeError, TypeError):
        return []
    # Drop anything whose fields did not come back as plain strings (mocked or
    # unexpected SDK shapes) so junk never lands in a cassette.
    return [
        b for b in blocks
        if all(isinstance(v, str) for k, v in b.items() if k != "type")
    ]


def _with_reasoning(metadata: dict[str, Any], response: Any) -> dict[str, Any]:
    """Attach captured reasoning blocks to span metadata when present."""
    blocks = _extract_reasoning_blocks(response)
    if blocks:
        metadata[REASONING_METADATA_KEY] = blocks
    return metadata


def _get_stop_reason(response: Any) -> str:
    try:
        return getattr(response, "stop_reason", "") or ""
    except AttributeError:
        return ""


# ---------------------------------------------------------------------------
# Adapter
# ---------------------------------------------------------------------------

class AnthropicAdapter:
    """Patches the Anthropic SDK to auto-record every messages.create() call.

    Works as both a **sync** and **async** context manager.  Patches the
    ``Messages`` and ``AsyncMessages`` classes so *all* client instances
    are captured.

    .. code-block:: python

        with AnthropicAdapter():
            response = client.messages.create(...)

        async with AnthropicAdapter():
            response = await client.messages.create(...)

    Spans are silently dropped when no :class:`CaptureContext` is active —
    so the adapter is safe to leave in place during non-test code paths.

    Raises:
        ImportError: if ``anthropic`` is not installed.
    """

    def __init__(self) -> None:
        self._Messages: Any = None
        self._AsyncMessages: Any = None
        self._original_sync_create: Any = None
        self._original_async_create: Any = None
        self._patched: bool = False

    # -- context manager protocol ------------------------------------------

    def __enter__(self) -> AnthropicAdapter:
        self._patch()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self._unpatch()

    async def __aenter__(self) -> AnthropicAdapter:
        self._patch()
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self._unpatch()

    # -- patching -----------------------------------------------------------

    def _patch(self) -> None:
        if self._patched:
            return
        try:
            from anthropic.resources.messages import (  # type: ignore[import]
                AsyncMessages,
                Messages,
            )
        except ImportError as exc:
            raise ImportError(
                "The 'anthropic' package is required for AnthropicAdapter. "
                "Install it with: pip install 'evalcraft[anthropic]'"
            ) from exc

        self._Messages = Messages
        self._AsyncMessages = AsyncMessages
        self._original_sync_create = Messages.create
        self._original_async_create = AsyncMessages.create

        adapter = self
        original_sync = self._original_sync_create
        original_async = self._original_async_create

        def patched_sync_create(self_messages: Any, *args: Any, **kwargs: Any) -> Any:
            start = time.monotonic()
            try:
                response = original_sync(self_messages, *args, **kwargs)
            except Exception as exc:
                duration_ms = (time.monotonic() - start) * 1000
                adapter._record_error(kwargs, duration_ms, str(exc))
                raise
            duration_ms = (time.monotonic() - start) * 1000
            adapter._record_response(kwargs, response, duration_ms)
            return response

        async def patched_async_create(self_messages: Any, *args: Any, **kwargs: Any) -> Any:
            start = time.monotonic()
            try:
                response = await original_async(self_messages, *args, **kwargs)
            except Exception as exc:
                duration_ms = (time.monotonic() - start) * 1000
                adapter._record_error(kwargs, duration_ms, str(exc))
                raise
            duration_ms = (time.monotonic() - start) * 1000
            adapter._record_response(kwargs, response, duration_ms)
            return response

        Messages.create = patched_sync_create  # type: ignore[method-assign]
        AsyncMessages.create = patched_async_create  # type: ignore[method-assign]
        self._patched = True

    def _unpatch(self) -> None:
        if not self._patched:
            return
        if self._Messages is not None and self._original_sync_create is not None:
            self._Messages.create = self._original_sync_create  # type: ignore[method-assign]
        if self._AsyncMessages is not None and self._original_async_create is not None:
            self._AsyncMessages.create = self._original_async_create  # type: ignore[method-assign]
        self._patched = False

    # -- recording helpers --------------------------------------------------

    def _record_response(self, kwargs: dict[str, Any], response: Any, duration_ms: float) -> None:
        ctx = get_active_context()
        if ctx is None or was_played_back(response):
            # A played-back response is recorded by playback itself.
            return

        model: str = getattr(response, "model", None) or kwargs.get("model", _UNKNOWN_MODEL)
        messages = kwargs.get("messages", [])
        input_str = _messages_to_str(messages) if isinstance(messages, list) else str(messages)
        output_str = _response_to_str(response)

        input_tokens = 0
        output_tokens = 0
        cache_read_tokens = 0
        cache_write_tokens = 0
        try:
            usage = response.usage
            if usage:
                # Anthropic's `input_tokens` already EXCLUDES cached tokens, which
                # matches evalcraft's "prompt_tokens = fresh input" convention.
                input_tokens = getattr(usage, "input_tokens", 0) or 0
                output_tokens = getattr(usage, "output_tokens", 0) or 0
                cache_read_tokens = _int_or_zero(getattr(usage, "cache_read_input_tokens", 0))
                cache_write_tokens = _int_or_zero(
                    getattr(usage, "cache_creation_input_tokens", 0)
                )
        except AttributeError:
            pass

        cost_usd = _estimate_cost(
            model, input_tokens, output_tokens,
            cache_read_tokens=cache_read_tokens,
            cache_write_tokens=cache_write_tokens,
        )

        ctx.record_llm_call(
            model=model,
            input=input_str,
            output=output_str,
            duration_ms=duration_ms,
            prompt_tokens=input_tokens,
            completion_tokens=output_tokens,
            cache_read_tokens=cache_read_tokens,
            cache_write_tokens=cache_write_tokens,
            cost_usd=cost_usd,
            metadata=_with_reasoning(
                {
                    "stop_reason": _get_stop_reason(response),
                    **request_metadata(kwargs, model),
                    **recording_metadata("anthropic", kwargs, response),
                },
                response,
            ),
        )

    def _record_error(self, kwargs: dict[str, Any], duration_ms: float, error: str) -> None:
        ctx = get_active_context()
        if ctx is None:
            return

        model: str = kwargs.get("model", _UNKNOWN_MODEL)
        messages = kwargs.get("messages", [])
        input_str = _messages_to_str(messages) if isinstance(messages, list) else str(messages)

        span = Span(
            kind=SpanKind.LLM_RESPONSE,
            name=f"llm:{model}",
            duration_ms=duration_ms,
            input=input_str,
            output=None,
            model=model,
            error=error,
        )
        ctx.record_span(span)
