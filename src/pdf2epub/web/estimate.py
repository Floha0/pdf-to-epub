"""Rough pilot-based estimates for a conversion or a review."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

from ..config import Prices
from ..models import Usage

# Per uncached page: (input, output, cache_read, seconds of the whole run with its parallel requests)
_PER_PAGE = {
    "both": (7000, 2600, 300, 5.3),
    "ember": (7600, 2000, 200, 2.0),
    "local": (0, 0, 0, 5.0),
    "review": (5000, 2500, 0, 3.0),
}


@dataclass
class Estimate:
    pages: int
    cached_pages: int
    input: int
    output: int
    cache_read: int
    cost: float
    cost_low: float
    cost_high: float
    seconds: float
    fresh_cost_low: float = 0.0
    fresh_cost_high: float = 0.0
    fresh_seconds: float = 0.0
    suggested_max_cost: float | None = None  # None: this mode costs nothing

    def to_dict(self) -> dict:
        return asdict(self)


def _limit(cost: float) -> float:
    """Three times the estimate in steps of 5 cents. It guards against a run that
    goes wrong and must not stop a normal one, so small jobs get 10 cents."""
    return round(max(0.10, math.ceil(cost * 60) / 20), 2)


def estimate(mode: str, wanted_pages: list[int], cached: int) -> Estimate:
    if mode not in _PER_PAGE:
        raise ValueError(f"unknown mode: {mode!r}")
    per_input, per_output, per_cache, per_seconds = _PER_PAGE[mode]
    pages = len(wanted_pages)
    cached_pages = max(0, min(cached, pages))
    fresh = pages - cached_pages
    usage = Usage(
        input=fresh * per_input,
        output=fresh * per_output,
        cache_read=fresh * per_cache,
    )
    cost = Prices().cost(usage)
    fresh_cost = Prices().cost(
        Usage(
            input=pages * per_input,
            output=pages * per_output,
            cache_read=pages * per_cache,
        )
    )
    return Estimate(
        pages=pages,
        cached_pages=cached_pages,
        input=usage.input,
        output=usage.output,
        cache_read=usage.cache_read,
        cost=cost,
        cost_low=cost * 0.65,
        cost_high=cost * 1.4,
        seconds=fresh * per_seconds,
        fresh_cost_low=fresh_cost * 0.65,
        fresh_cost_high=fresh_cost * 1.4,
        fresh_seconds=pages * per_seconds,
        suggested_max_cost=_limit(cost) if mode != "local" else None,
    )
