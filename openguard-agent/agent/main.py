"""Unified CLI entrypoint for OGKAgent.exe (--enroll, --runtime, --tray)."""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from agent.core.config import load_config, save_config
from agent.core.logger import get_logger

logger = get_logger()


def _resolve_cert_paths(ca_cert: str, pinned_cert: str) -> tuple[str, str]:
    base = Path.cwd()
    ca = Path(ca_cert) if Path(ca_cert).is_absolute() else (base / ca_cert).resolve()
    pinned = (
        Path(pinned_cert) if Path(pinned_cert).is_absolute() else (base / pinned_cert).resolve()
    )
    return str(ca), str(pinned)


def run_enroll_mode(
    code: str,
    host: str,
    port: int,
    ca_cert: str,
    pinned_cert: str,
    device_name: str | None,
) -> int:
    from agent.core.sync_client import enroll

    pairing_code = code.strip()
    if not pairing_code:
        pairing_code = input("Nhap ma ghep doi 8 ky tu tu Web Dashboard: ").strip()
    if not pairing_code:
        logger.error("Ma ghep doi khong duoc rong")
        return 1

    ca_abs, pinned_abs = _resolve_cert_paths(ca_cert, pinned_cert)
    cfg = load_config()
    cfg["server_host"] = host
    cfg["server_port"] = int(port)
    cfg["ca_cert_path"] = ca_abs
    cfg["pinned_cert_path"] = pinned_abs
    save_config(cfg)

    url = f"https://{host}:{int(port)}"
    result = enroll(
        url,
        pairing_code,
        verify_cert_path=ca_abs,
        pinned_cert_path=pinned_abs,
        device_name=device_name,
    )
    print(f"Enroll thanh cong! device_id={result['device_id']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OpenGuard Kids Unified Agent (OGKAgent.exe)")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--enroll", action="store_true", help="Ghep doi thiet bi moi")
    mode_group.add_argument("--runtime", action="store_true", help="Chay AgentRuntime")
    mode_group.add_argument("--tray", action="store_true", help="Chay Tray UI trong User Session")

    parser.add_argument("--code", default="", help="Ma ghep doi 8 ky tu")
    parser.add_argument("--host", default="127.0.0.1", help="IP/Hostname Server")
    parser.add_argument("--port", type=int, default=8443, help="Cong HTTPS Server")
    parser.add_argument("--ca-cert", default="./certs/ca.crt", help="Duong dan ca.crt")
    parser.add_argument("--pinned-cert", default="./certs/server.crt", help="Duong dan server.crt")
    parser.add_argument("--device-name", default=None, help="Ten thiet bi hien thi")
    parser.add_argument("--no-dns", action="store_true", help="Tat DNSProxyWorker khi dev")

    args, _unknown = parser.parse_known_args(argv)

    if args.enroll:
        return run_enroll_mode(
            code=args.code,
            host=args.host,
            port=args.port,
            ca_cert=args.ca_cert,
            pinned_cert=args.pinned_cert,
            device_name=args.device_name,
        )

    if args.tray:
        from agent.tray.tray_app import main as tray_main

        tray_main()
        return 0

    if args.runtime:
        from agent.service.agent_runtime import main as runtime_main

        runtime_main(["--no-dns"] if args.no_dns else [])
        return 0

    cfg = load_config()
    logger.info("OGK-Agent skeleton khởi động (enrolled=%s)", cfg.get("enrolled"))
    try:
        while True:
            logger.debug("Agent heartbeat loop (skeleton)...")
            time.sleep(5)
    except KeyboardInterrupt:
        logger.info("Đã dừng Agent skeleton.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
