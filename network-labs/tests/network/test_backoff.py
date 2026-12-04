"""Tests for shared exponential backoff with jitter helper (OGK-093)."""

import random

from shared.backoff import compute_backoff_with_jitter


def test_exponential_backoff_bounds_and_cap():
    rng = random.Random(42)
    wait1 = compute_backoff_with_jitter(attempt=1, base_sec=5.0, max_sec=600.0, rng=rng)
    assert 5.0 <= wait1 <= 6.0

    wait3 = compute_backoff_with_jitter(attempt=3, base_sec=5.0, max_sec=600.0, rng=rng)
    assert 20.0 <= wait3 <= 24.0

    capped = compute_backoff_with_jitter(attempt=20, base_sec=10.0, max_sec=600.0, jitter_ratio=0.0)
    assert capped == 600.0


def test_zero_or_negative_attempt_clamped_to_base():
    wait0 = compute_backoff_with_jitter(attempt=0, base_sec=5.0, max_sec=600.0, jitter_ratio=0.0)
    assert wait0 == 5.0
