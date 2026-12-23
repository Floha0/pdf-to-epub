"""Settings for one run."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from .models import Usage

MODES = ("both", "ember", "local")
BOOKS_DIR = Path("books")  # the user's books: pdf/ and epub/
LANGUAGES = ("tr", "en")


@dataclass(frozen=True)
class Prices:
    """USD per million tokens."""

    input: float = 0.07
    output: float = 0.35
    cache_read: float = 0.002

    def cost(self, usage: Usage) -> float:
        return (
            usage.input * self.input
            + usage.output * self.output
            + usage.cache_read * self.cache_read
        ) / 1_000_000


@dataclass(frozen=True)
class Config:
    language: str
    mode: str = "both"
    dpi: int = 300
    ember_workers: int = 8
    max_arbiter_rounds: int = 2
    ollama_url: str = "http://127.0.0.1:11434"
    glm_model: str = "glm-ocr"
    ember_url: str = "https://api.meta.ai"
    ember_model: str = "muse-ember-1.1"
    # Pilot, December 2026: "low" reads as well as the default at a third of the cost.
    read_effort: str = "low"
    check_effort: str = "medium"
    # Same 20 pages: "low" found the same letter errors as "medium" for 37% less.
    review_effort: str = "low"
    prices: Prices = field(default_factory=Prices)

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        if self.language not in LANGUAGES:
            raise ValueError(f"language must be one of {LANGUAGES}")
        host = urlparse(self.ollama_url).hostname
        if self.mode == "local" and host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("local mode needs Ollama on this machine")

    @property
    def uses_ember(self) -> bool:
        """False means no page may leave this machine."""
        return self.mode != "local"

    @property
    def uses_glm(self) -> bool:
        return self.mode != "ember"
