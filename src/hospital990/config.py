"""Run configuration: one TOML file per configuration, hashed so results can name it."""

from __future__ import annotations

import hashlib
import json
import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

Tier = Literal["cheap", "strong"]


class Models(BaseModel):
    cheap: str
    strong: str


class Thinking(BaseModel):
    cheap: str
    strong: str


class Routing(BaseModel):
    min_ocr_conf: float
    min_text_layer_chars: int
    vision_tier: Tier = "strong"


class Render(BaseModel):
    ocr_dpi: int
    image_dpi: int
    strip_dpi: int
    strip_height: float


class LLMSettings(BaseModel):
    timeout_s: float
    max_attempts: int
    backoff_base_s: float
    backoff_max_s: float
    max_output_tokens: int


class Limits(BaseModel):
    rpm: int
    tpm: int
    rpd: int

    @property
    def known(self) -> bool:
        return self.rpm > 0 and self.tpm > 0 and self.rpd > 0


class Price(BaseModel):
    input: float
    output: float


class RunConfig(BaseModel):
    name: str
    models: Models
    thinking: Thinking
    routing: Routing
    render: Render
    llm: LLMSettings
    limits: dict[str, Limits]
    prices: dict[str, Price]

    @classmethod
    def load(cls, path: Path) -> RunConfig:
        return cls.model_validate(tomllib.loads(path.read_text()))

    def model_id(self, tier: Tier) -> str:
        return getattr(self.models, tier)

    def thinking_level(self, tier: Tier) -> str:
        return getattr(self.thinking, tier)

    def config_hash(self) -> str:
        canonical = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()

    def cost_usd(self, model: str, input_tokens: int, output_tokens: int) -> float:
        """List-price cost for reference. Output includes thinking tokens."""
        p = self.prices.get(model)
        if p is None:
            return 0.0
        return (input_tokens * p.input + output_tokens * p.output) / 1_000_000
