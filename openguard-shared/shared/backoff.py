"""Exponential backoff with jitter shared across agent workers and network labs."""

from __future__ import annotations

import random


def compute_backoff_with_jitter(
    attempt: int,
    base_sec: float = 1.0,
    max_sec: float = 600.0,
    jitter_ratio: float = 0.2,
    rng: random.Random | None = None,
) -> float:
    """Compute bounded exponential backoff (1-based attempt) plus additive positive jitter."""
    effective_attempt = max(1, int(attempt))
    base = min(float(max_sec), float(base_sec) * (2 ** (effective_attempt - 1)))
    if jitter_ratio <= 0.0:
        return base
    rand_fn = rng.uniform if rng is not None else random.uniform
    return base + rand_fn(0.0, base * float(jitter_ratio))
