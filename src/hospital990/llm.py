"""The LLM provider behind one small interface, so it can be swapped.

GeminiClient calls the Gemini API through the official google-genai SDK. Retries use
exponential backoff with full jitter and honor the server's RetryInfo delay. A daily
quota error is not retried: waiting minutes will not help.
"""

from __future__ import annotations

import os
import random
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

RETRYABLE_CODES = {429, 500, 502, 503, 504}


@dataclass(frozen=True)
class ImagePart:
    data: bytes
    mime_type: str = "image/png"


Part = str | ImagePart


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0  # visible answer tokens
    thinking_tokens: int = 0

    @property
    def billed_output_tokens(self) -> int:
        return self.output_tokens + self.thinking_tokens


@dataclass
class LLMResponse:
    text: str
    model: str
    usage: Usage
    latency_s: float
    attempts: int
    finish_reason: str | None = None
    errors: list[str] = field(default_factory=list)  # retried errors, oldest first


class LLMError(RuntimeError):
    def __init__(self, message: str, code: int | None = None, attempts: int = 0):
        super().__init__(message)
        self.code = code
        self.attempts = attempts


class DailyQuotaExhausted(LLMError):
    pass


class LLMClient(Protocol):
    def generate(
        self,
        *,
        model: str,
        parts: Sequence[Part],
        json_schema: dict[str, Any],
        thinking_level: str,
        max_output_tokens: int,
    ) -> LLMResponse: ...


def backoff_delay(attempt: int, base: float, cap: float, rng: random.Random) -> float:
    """Full jitter: uniform in [0, min(cap, base * 2**(attempt-1))]."""
    return rng.uniform(0.0, min(cap, base * 2 ** (attempt - 1)))


def server_retry_delay(details: Any) -> float | None:
    """Read google.rpc.RetryInfo.retryDelay ("17s" or "1.5s") from error details."""
    for d in details or []:
        if isinstance(d, dict) and d.get("@type", "").endswith("RetryInfo"):
            m = re.fullmatch(r"([\d.]+)s", str(d.get("retryDelay", "")))
            if m:
                return float(m.group(1))
    return None


def is_daily_quota(details: Any, message: str) -> bool:
    text = f"{details} {message}".lower()
    return "perday" in text.replace(" ", "") or "per day" in text


class GeminiClient:
    def __init__(
        self,
        api_key: str | None = None,
        *,
        timeout_s: float = 120,
        max_attempts: int = 5,
        backoff_base_s: float = 2.0,
        backoff_max_s: float = 60.0,
        sleep: Callable[[float], None] = time.sleep,
        rng: random.Random | None = None,
        sdk_client: Any = None,
    ):
        self.max_attempts = max_attempts
        self.backoff_base_s = backoff_base_s
        self.backoff_max_s = backoff_max_s
        self.sleep = sleep
        self.rng = rng or random.Random()
        if sdk_client is None:
            from google import genai
            from google.genai import types

            key = api_key or os.environ.get("GEMINI_API_KEY")
            if not key:
                raise LLMError("GEMINI_API_KEY is not set (put it in .env)")
            sdk_client = genai.Client(
                api_key=key, http_options=types.HttpOptions(timeout=int(timeout_s * 1000))
            )
        self._client = sdk_client

    def _contents(self, parts: Sequence[Part]) -> list[Any]:
        from google.genai import types

        out: list[Any] = []
        for p in parts:
            if isinstance(p, ImagePart):
                out.append(types.Part.from_bytes(data=p.data, mime_type=p.mime_type))
            else:
                out.append(p)
        return out

    def generate(
        self,
        *,
        model: str,
        parts: Sequence[Part],
        json_schema: dict[str, Any],
        thinking_level: str,
        max_output_tokens: int,
    ) -> LLMResponse:
        from google.genai import errors, types

        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_json_schema=json_schema,
            thinking_config=types.ThinkingConfig(thinking_level=thinking_level),
            max_output_tokens=max_output_tokens,
        )
        contents = self._contents(parts)
        seen: list[str] = []
        start = time.monotonic()
        for attempt in range(1, self.max_attempts + 1):
            try:
                resp = self._client.models.generate_content(
                    model=model, contents=contents, config=config
                )
            except errors.APIError as e:
                details = (e.details or {}).get("error", {}).get("details") if e.details else None
                msg = f"{e.code} {e.status}: {e.message}"
                if e.code == 429 and is_daily_quota(details, e.message or ""):
                    raise DailyQuotaExhausted(msg, e.code, attempt) from e
                if e.code not in RETRYABLE_CODES or attempt == self.max_attempts:
                    raise LLMError(msg, e.code, attempt) from e
                seen.append(msg)
                wait = server_retry_delay(details)
                if wait is None:
                    wait = backoff_delay(attempt, self.backoff_base_s, self.backoff_max_s, self.rng)
                self.sleep(wait)
                continue
            except Exception as e:  # network errors and timeouts from the HTTP layer
                msg = f"{type(e).__name__}: {e}"
                if attempt == self.max_attempts:
                    raise LLMError(msg, None, attempt) from e
                seen.append(msg)
                self.sleep(
                    backoff_delay(attempt, self.backoff_base_s, self.backoff_max_s, self.rng)
                )
                continue
            um = resp.usage_metadata
            usage = Usage(
                input_tokens=(um.prompt_token_count or 0) if um else 0,
                output_tokens=(um.candidates_token_count or 0) if um else 0,
                thinking_tokens=(um.thoughts_token_count or 0) if um else 0,
            )
            finish = None
            if resp.candidates and resp.candidates[0].finish_reason is not None:
                finish = str(resp.candidates[0].finish_reason.name)
            return LLMResponse(
                text=resp.text or "",
                model=model,
                usage=usage,
                latency_s=time.monotonic() - start,
                attempts=attempt,
                finish_reason=finish,
                errors=seen,
            )
        raise LLMError("unreachable")  # pragma: no cover
