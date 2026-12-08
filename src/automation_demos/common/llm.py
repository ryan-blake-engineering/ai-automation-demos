"""Shared Claude API helpers: one place for model choice, error handling and usage accounting."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, cast

import anthropic
from anthropic.types.beta import BetaMessage, BetaMessageParam, BetaOutputConfigParam
from pydantic import BaseModel, ValidationError

MODEL = os.environ.get("DEMO_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("DEMO_EFFORT", "medium")

# If a safety classifier declines a request, let the API retry it on a fallback
# model inside the same call. Set DEMO_FALLBACKS=0 to turn this off.
USE_FALLBACKS = os.environ.get("DEMO_FALLBACKS", "1") != "0"
FALLBACK_BETA = "server-side-fallback-2026-07-01"


@dataclass(frozen=True)
class Price:
    """List price in USD per million tokens, used only for the cost estimate in run summaries."""

    input: float
    output: float
    cache_write: float  # 5-minute cache writes
    cache_read: float
    # Some models charge a higher rate for the whole request once the prompt passes a size.
    long_prompt_over: int | None = None
    long_prompt_multiplier: float = 1.0


# From https://platform.claude.com/docs/en/about-claude/pricing, checked December 2026.
PRICES = {
    "claude-opus-5-5": Price(input=4.00, output=20.00, cache_write=5.00, cache_read=0.20),
    "claude-sonnet-5-5": Price(input=2.00, output=10.00, cache_write=2.50, cache_read=0.10),
    "claude-haiku-5-5": Price(
        input=0.10,
        output=0.50,
        cache_write=0.125,
        cache_read=0.01,
        long_prompt_over=100_000,
        long_prompt_multiplier=5.0,
    ),
}


def price_for(model: str) -> Price | None:
    """The price of the model that answered. Responses may name a dated version of a model."""
    return next((price for name, price in PRICES.items() if model.startswith(name)), None)


# Message content: plain text, or a list of content blocks (text, document, image).
Content = str | list[dict[str, Any]]


class LLMError(Exception):
    """A model call failed in a way the caller should record and move past."""


class ConfigError(Exception):
    """The run cannot proceed at all (no usable credentials). Stops the batch."""


NO_KEY = "No API credentials found. Set ANTHROPIC_API_KEY and run again."


def run_cli(main: Callable[[], int]) -> int:
    """Run a command-line entry point, turning setup problems into a short message."""
    try:
        return main()
    except ConfigError as exc:
        print(f"\n{exc}", file=sys.stderr)
        return 2


@dataclass
class Usage:
    """Token counts and an estimated cost, accumulated over every call in a run."""

    input_tokens: int = 0  # everything sent, including tokens written to or read from the cache
    output_tokens: int = 0
    calls: int = 0
    cost: float = 0.0
    unpriced_calls: int = 0

    def add(self, response: BetaMessage) -> None:
        usage = response.usage
        fresh = usage.input_tokens or 0
        written = usage.cache_creation_input_tokens or 0
        read = usage.cache_read_input_tokens or 0
        output = usage.output_tokens or 0
        self.input_tokens += fresh + written + read
        self.output_tokens += output
        self.calls += 1

        # Priced by the model that answered, which differs from MODEL when a fallback handled the call.
        price = price_for(response.model)
        if price is None:
            self.unpriced_calls += 1
            return
        long_prompt = price.long_prompt_over is not None and fresh + written + read > price.long_prompt_over
        rate = price.long_prompt_multiplier if long_prompt else 1.0
        self.cost += (
            rate
            * (fresh * price.input + written * price.cache_write + read * price.cache_read + output * price.output)
            / 1_000_000
        )

    def estimated_cost(self) -> float | None:
        """None when any call was answered by a model with no known price."""
        return None if self.unpriced_calls else self.cost

    def summary(self) -> str:
        cost = self.estimated_cost()
        cost_text = f", about ${cost:.3f}" if cost is not None else ""
        calls = "1 model call" if self.calls == 1 else f"{self.calls} model calls"
        return f"{calls}, {self.input_tokens:,} input and {self.output_tokens:,} output tokens{cost_text}"


def make_client() -> anthropic.Anthropic:
    """The production client. Credentials come from the environment (ANTHROPIC_API_KEY).

    The SDK retries rate limits, timeouts and 5xx responses itself; the retry
    count is raised from its default of 2 because these are unattended batch runs.
    """
    try:
        return anthropic.Anthropic(max_retries=4)
    except anthropic.CredentialsError as exc:
        raise ConfigError(f"Could not load API credentials: {exc}") from exc


def _check_stop(response: BetaMessage) -> None:
    if response.stop_reason == "refusal":
        category = getattr(response.stop_details, "category", None) if response.stop_details else None
        raise LLMError(f"model declined the request (category: {category or 'unspecified'})")
    if response.stop_reason == "max_tokens":
        raise LLMError("response was cut off at the output limit")


def _translate(exc: anthropic.APIError) -> Exception:
    if isinstance(exc, anthropic.AuthenticationError):
        return ConfigError("The API rejected the credentials. Check ANTHROPIC_API_KEY.")
    if isinstance(exc, anthropic.PermissionDeniedError):
        return LLMError("API key lacks permission for this model")
    if isinstance(exc, anthropic.BadRequestError):
        return LLMError(f"request rejected: {exc.message}")
    if isinstance(exc, anthropic.RateLimitError):
        return LLMError("rate limited after retries")
    if isinstance(exc, anthropic.APIStatusError):
        return LLMError(f"API error {exc.status_code}: {exc.message}")
    if isinstance(exc, anthropic.APIConnectionError):
        return LLMError("network error reaching the API")
    return LLMError(str(exc))


@contextmanager
def _api_errors() -> Iterator[None]:
    """Map SDK exceptions onto the two kinds callers handle: LLMError and ConfigError."""
    try:
        yield
    except anthropic.CredentialsError as exc:
        raise ConfigError(f"Could not load API credentials: {exc}") from exc
    except anthropic.APIError as exc:
        raise _translate(exc) from exc
    except TypeError as exc:
        # The SDK raises TypeError when it finds no credentials at all.
        if "authentication" in str(exc).lower():
            raise ConfigError(NO_KEY) from exc
        raise


def _messages(content: Content) -> list[BetaMessageParam]:
    return [cast(BetaMessageParam, {"role": "user", "content": content})]


def _output_config() -> BetaOutputConfigParam:
    return cast(BetaOutputConfigParam, {"effort": EFFORT})


def _extra() -> dict[str, Any]:
    return {"betas": [FALLBACK_BETA], "fallbacks": "default"} if USE_FALLBACKS else {}


def structured[T: BaseModel](
    client: anthropic.Anthropic,
    *,
    system: str,
    content: Content,
    schema: type[T],
    usage: Usage,
    max_tokens: int = 16000,
) -> T:
    """One model call whose answer is validated against `schema`.

    A reply that was cut off, declined or malformed cannot be validated, so it
    is raised as an LLMError like any other failed item.
    """
    try:
        with _api_errors():
            response = client.beta.messages.parse(
                model=MODEL,
                max_tokens=max_tokens,
                system=system,
                messages=_messages(content),
                output_format=schema,
                output_config=_output_config(),
                **_extra(),
            )
    except ValidationError as exc:
        # The SDK validates while parsing, so the response and its token counts are not available here.
        raise LLMError("reply did not match the expected structure (cut off, declined or malformed)") from exc
    usage.add(response)
    _check_stop(response)
    if response.parsed_output is None:
        raise LLMError("model returned no structured output")
    return response.parsed_output


def create(
    client: anthropic.Anthropic,
    *,
    system: str,
    content: Content,
    usage: Usage,
    max_tokens: int = 16000,
) -> BetaMessage:
    """One free-text model call. Returns the full response so callers can read citations."""
    with _api_errors():
        response: BetaMessage = client.beta.messages.create(
            model=MODEL,
            max_tokens=max_tokens,
            system=system,
            messages=_messages(content),
            output_config=_output_config(),
            **_extra(),
        )
    usage.add(response)
    _check_stop(response)
    return response
