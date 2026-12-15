"""Versioned prompt files: front matter (version, model tier, temperature) + body."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

PROMPT_DIR = Path(__file__).parent


@dataclass(frozen=True)
class Prompt:
    name: str
    version: str
    model_tier: str
    temperature: float
    text: str


@lru_cache(maxsize=None)
def load_prompt(name: str) -> Prompt:
    raw = (PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8")
    _, header, body = raw.split("---", 2)
    meta = dict(line.split(":", 1) for line in header.strip().splitlines())
    meta = {k.strip(): v.strip() for k, v in meta.items()}
    return Prompt(
        name=name,
        version=meta["version"],
        model_tier=meta.get("model_tier", "primary"),
        temperature=float(meta.get("temperature", 0.2)),
        text=body.strip(),
    )
