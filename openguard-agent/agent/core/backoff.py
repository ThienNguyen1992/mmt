"""Exponential backoff with jitter for Agent reconnection workers."""

from __future__ import annotations

import random


def compute_backoff_with_jitter(
    attempt: int,
    base_sec: float = 1.0,
    max_sec: float = 600.0,
    jitter_ratio: float = 0.2,
    rng: random.Random | None = None,
) -> float:
    """Compute bounded exponential backoff (1-based attempt) plus additive positive jitter.

    Công thức: ``base = min(max_sec, base_sec * 2^(attempt - 1))``, cộng ngẫu nhiên [0, +ratio].
    Jitter dương giúp rải đều thời điểm kết nối lại, tránh nhiều máy/worker gửi request cùng lúc.

    Ví dụ Input: ``base_sec=5.0, max_sec=300.0, jitter_ratio=0.2``
    - ``attempt=1`` -> ``base=5.0s``  -> trả về trong ``[5.0, 6.0]`` giây
    - ``attempt=3`` -> ``base=20.0s`` -> trả về trong ``[20.0, 24.0]`` giây
    - ``attempt=8`` -> chạm trần ``300.0s`` -> trả về trong ``[300.0, 360.0]`` giây
    """
    effective_attempt = max(1, int(attempt))
    base = min(float(max_sec), float(base_sec) * (2 ** (effective_attempt - 1)))
    if jitter_ratio <= 0.0:
        return base
    rand_fn = rng.uniform if rng is not None else random.uniform
    return base + rand_fn(0.0, base * float(jitter_ratio))
