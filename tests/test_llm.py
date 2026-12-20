"""GeminiClient with a fake SDK client: no network, no API key, no quota."""

import random
from types import SimpleNamespace

import pytest
from google.genai import errors

from hospital990.llm import (
    DailyQuotaExhausted,
    GeminiClient,
    ImagePart,
    LLMError,
    backoff_delay,
    server_retry_delay,
)


def _ok(text='{"a": 1}'):
    return SimpleNamespace(
        text=text,
        usage_metadata=SimpleNamespace(
            prompt_token_count=1200, candidates_token_count=300, thoughts_token_count=50
        ),
        candidates=[SimpleNamespace(finish_reason=SimpleNamespace(name="STOP"))],
    )


def _api_error(code, status, message="x", details=None):
    body = {"error": {"code": code, "status": status, "message": message, "details": details or []}}
    return errors.APIError(code, body)


class FakeModels:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def generate_content(self, *, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


def _client(outcomes, **kw):
    fake = FakeModels(outcomes)
    sleeps: list[float] = []
    c = GeminiClient(
        sdk_client=SimpleNamespace(models=fake),
        sleep=sleeps.append,
        rng=random.Random(0),
        **kw,
    )
    return c, fake, sleeps


def _gen(c, parts=("hello",)):
    return c.generate(
        model="m",
        parts=list(parts),
        json_schema={"type": "object"},
        thinking_level="minimal",
        max_output_tokens=100,
    )


def test_success_reports_usage_and_config():
    c, fake, sleeps = _client([_ok()])
    r = _gen(c, ["prompt", ImagePart(b"\x89PNG", "image/png")])
    assert r.text == '{"a": 1}'
    assert (r.usage.input_tokens, r.usage.output_tokens, r.usage.thinking_tokens) == (1200, 300, 50)
    assert r.usage.billed_output_tokens == 350
    assert r.attempts == 1 and r.finish_reason == "STOP" and sleeps == []
    cfg = fake.calls[0]["config"]
    assert cfg.response_mime_type == "application/json"
    assert cfg.response_json_schema == {"type": "object"}
    assert cfg.thinking_config.thinking_level.value.lower() == "minimal"
    assert fake.calls[0]["contents"][0] == "prompt"
    assert fake.calls[0]["contents"][1].inline_data.mime_type == "image/png"


def test_retries_rate_limit_using_server_delay():
    retry = [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "17s"}]
    c, _, sleeps = _client([_api_error(429, "RESOURCE_EXHAUSTED", details=retry), _ok()])
    r = _gen(c)
    assert r.attempts == 2
    assert sleeps == [17.0]
    assert len(r.errors) == 1 and r.errors[0].startswith("429")


def test_retries_server_errors_with_jittered_backoff():
    c, _, sleeps = _client(
        [_api_error(503, "UNAVAILABLE"), _api_error(500, "INTERNAL"), _ok()],
        backoff_base_s=2.0,
        backoff_max_s=60.0,
    )
    assert _gen(c).attempts == 3
    assert 0 <= sleeps[0] <= 2.0 and 0 <= sleeps[1] <= 4.0


def test_retries_network_errors():
    c, _, sleeps = _client([TimeoutError("read timed out"), _ok()])
    assert _gen(c).attempts == 2 and len(sleeps) == 1


def test_does_not_retry_bad_request():
    c, fake, sleeps = _client([_api_error(400, "INVALID_ARGUMENT"), _ok()])
    with pytest.raises(LLMError) as e:
        _gen(c)
    assert e.value.code == 400 and len(fake.calls) == 1 and sleeps == []


def test_daily_quota_is_not_retried():
    details = [
        {"@type": "QuotaFailure", "violations": [{"quotaId": "GenerateRequestsPerDayPerProject"}]}
    ]
    c, fake, _ = _client([_api_error(429, "RESOURCE_EXHAUSTED", details=details), _ok()])
    with pytest.raises(DailyQuotaExhausted):
        _gen(c)
    assert len(fake.calls) == 1


def test_gives_up_after_max_attempts():
    c, fake, _ = _client([_api_error(503, "UNAVAILABLE")] * 3, max_attempts=3)
    with pytest.raises(LLMError) as e:
        _gen(c)
    assert e.value.attempts == 3 and len(fake.calls) == 3


def test_backoff_delay_is_capped():
    rng = random.Random(1)
    assert all(0 <= backoff_delay(10, 2.0, 60.0, rng) <= 60.0 for _ in range(100))


def test_server_retry_delay_parses_fractional_seconds():
    assert server_retry_delay([{"@type": "x.RetryInfo", "retryDelay": "1.5s"}]) == 1.5
    assert server_retry_delay([{"@type": "other"}]) is None
    assert server_retry_delay(None) is None
