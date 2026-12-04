"""Benchmark Policy Propagation Latency (must stay <= 60s)."""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import ssl
import time
import urllib.request
from typing import Any


def build_opener(
    ca_cert: str | None = None,
) -> tuple[urllib.request.OpenerDirector, ssl.SSLContext | None]:
    ctx: ssl.SSLContext | None = None
    handlers: list[urllib.request.BaseHandler] = [
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
    ]
    if ca_cert:
        ctx = ssl.create_default_context(cafile=ca_cert)
        handlers.append(urllib.request.HTTPSHandler(context=ctx))
    return urllib.request.build_opener(*handlers), ctx


def http_json(
    opener: urllib.request.OpenerDirector,
    url: str,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, Any]]:
    raw = json.dumps(payload).encode("utf-8") if payload is not None else None
    req_headers = dict(headers or {})
    if payload is not None:
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=raw, method=method, headers=req_headers)
    with opener.open(req, timeout=10) as resp:
        body = resp.read().decode("utf-8")
        return int(resp.status), (json.loads(body) if body else {})


def default_policy_content(quota_weekday_min: int) -> dict[str, Any]:
    return {
        "quota_weekday_min": quota_weekday_min,
        "quota_weekend_min": 120,
        "weekly_schedule": "A" * 336,
        "app_rules": {"mode": "blacklist", "rules": [], "group_quotas_min": {}},
        "domain_rules": {
            "blocked_categories": ["social_media", "inappropriate"],
            "custom_blocked_domains": [],
            "custom_allowed_domains": [],
            "safesearch_enforce": True,
            "age_preset": "6-11",
        },
    }


def measure_policy_propagation(
    base_url: str,
    email: str,
    password: str,
    device_id: str,
    device_token: str,
    ca_cert: str | None = None,
    rounds: int = 3,
    poll_interval_sec: float = 0.5,
) -> dict[str, Any]:
    """Measure RTT from POST /policy/{device_id} until GET /policy/{device_id} catches up."""
    base = base_url.rstrip("/")
    opener, _ = build_opener(ca_cert=ca_cert)

    _, login_data = http_json(
        opener,
        f"{base}/auth/login",
        method="POST",
        payload={"email": email, "password": password},
    )
    csrf_tok = login_data["csrf_token"]

    latencies_ms: list[float] = []
    for i in range(rounds):
        t0 = time.perf_counter()
        _, post_data = http_json(
            opener,
            f"{base}/policy/{device_id}",
            method="POST",
            payload={"content": default_policy_content(60 + i)},
            headers={"X-CSRF-Token": csrf_tok},
        )
        target_version = int(post_data["version"])

        while True:
            _, pull_data = http_json(
                opener,
                f"{base}/policy/{device_id}",
                method="GET",
                headers={"Authorization": f"Bearer {device_token}"},
            )
            if int(pull_data.get("version", 0)) >= target_version:
                break
            if (time.perf_counter() - t0) > 60.0:
                raise TimeoutError(f"Policy propagation exceeded 60s for version={target_version}")
            time.sleep(poll_interval_sec)

        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

    return {
        "rounds": rounds,
        "min_ms": round(min(latencies_ms), 2),
        "avg_ms": round(sum(latencies_ms) / len(latencies_ms), 2),
        "max_ms": round(max(latencies_ms), 2),
        "passed_sla_60s": max(latencies_ms) <= 60_000.0,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark OGK-083 Policy Propagation Latency")
    parser.add_argument("--base-url", default="https://127.0.0.1:8443")
    parser.add_argument("--ca-cert", default=None)
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--device-id", required=True)
    parser.add_argument("--device-token", required=True)
    parser.add_argument("--rounds", type=int, default=3)
    args = parser.parse_args()

    result = measure_policy_propagation(
        base_url=args.base_url,
        email=args.email,
        password=args.password,
        device_id=args.device_id,
        device_token=args.device_token,
        ca_cert=args.ca_cert,
        rounds=args.rounds,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
