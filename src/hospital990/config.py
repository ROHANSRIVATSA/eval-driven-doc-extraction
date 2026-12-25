"""Run configuration: one TOML file per configuration, hashed so results can name it."""

from __future__ import annotations

import hashlib
import json
import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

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


class SchemaSettings(BaseModel):
    # Ask for both Form 990 Part I columns and pick in code (Phase 4 fix).
    part1_both_columns: bool = False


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
    schema_: SchemaSettings = Field(default_factory=SchemaSettings, alias="schema")

    model_config = ConfigDict(populate_by_name=True)

    @classmethod
    def load(cls, path: Path) -> RunConfig:
        return cls.model_validate(tomllib.loads(path.read_text()))

    def model_id(self, tier: Tier) -> str:
        return getattr(self.models, tier)

    def thinking_level(self, tier: Tier) -> str:
        return getattr(self.thinking, tier)

    def config_hash(self) -> str:
        data = self.model_dump(mode="json")
        if self.schema_ == SchemaSettings():
            data.pop("schema_")  # default settings keep the hash of configs written before them
        else:
            # A non-default schema also hashes its prompt and JSON schema, so editing them
            # gives a new run ID instead of resuming an older run with stale predictions.
            from hospital990.schema import schema_for

            prompt, _, js, _ = schema_for(self.schema_.part1_both_columns)
            data["schema_fingerprint"] = hashlib.sha256(
                json.dumps([prompt, js], sort_keys=True).encode()
            ).hexdigest()
        canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()

    def cost_usd(self, model: str, input_tokens: int, output_tokens: int) -> float:
        """List-price cost for reference. Output includes thinking tokens."""
        p = self.prices.get(model)
        if p is None:
            return 0.0
        return (input_tokens * p.input + output_tokens * p.output) / 1_000_000
