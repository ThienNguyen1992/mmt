"""Điểm vào CLI thống nhất cho OGKAgent.exe (--enroll, --runtime, --tray)."""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from agent.core.config import load_config, save_config
from agent.core.logger import get_logger

logger = get_logger()


# Các bước:
# 1. Lấy thư mục làm việc hiện tại làm gốc chuẩn hóa.
# 2. Chuyển đường dẫn `ca_cert` và `pinned_cert` sang đường dẫn tuyệt đối nếu là đường dẫn tương đối.
# 3. Trả về cặp chuỗi đường dẫn tuyệt đối `(ca, pinned)`.
def _resolve_cert_paths(ca_cert: str, pinned_cert: str) -> tuple[str, str]:
    """Chuẩn hóa đường dẫn chứng chỉ CA và server cert thành đường dẫn tuyệt đối.

    Ví dụ Input: ca_cert="./certs/ca.crt", pinned_cert="./certs/server.crt"
    Ví dụ Output: ("C:/.../certs/ca.crt", "C:/.../certs/server.crt")
    """
    base = Path.cwd()
    ca = Path(ca_cert) if Path(ca_cert).is_absolute() else (base / ca_cert).resolve()
    pinned = (
        Path(pinned_cert) if Path(pinned_cert).is_absolute() else (base / pinned_cert).resolve()
    )
    return str(ca), str(pinned)


# Các bước:
# 1. Nạp hàm `enroll` từ `agent.core.sync_client` và đọc/nhập mã ghép đôi 8 ký tự.
# 2. Kiểm tra mã ghép đôi không rỗng; nếu rỗng thì ghi log lỗi và trả về mã thoát 1.
# 3. Chuẩn hóa đường dẫn chứng chỉ CA/server, cập nhật và lưu cấu hình vào `agent_config.json`.
# 4. Gọi `enroll` tới `https://{host}:{port}` rồi in `device_id` và trả về 0.
def run_enroll_mode(
    code: str,
    host: str,
    port: int,
    ca_cert: str,
    pinned_cert: str,
    device_name: str | None,
    public_ca: bool = False,
) -> int:
    """Chạy chế độ ghép đôi thiết bị với máy chủ bằng mã pairing 8 ký tự.

    Ví dụ Input: code="AB12CD34", host="127.0.0.1", port=8443,
        ca_cert="./certs/ca.crt", pinned_cert="./certs/server.crt", device_name="May-Be-An"
    Ví dụ Output: 0 (nếu enroll thành công) hoặc 1 (nếu thiếu mã ghép đôi)
    """
    from agent.core.sync_client import enroll

    pairing_code = code.strip()
    if not pairing_code:
        pairing_code = input("Nhap ma ghep doi 8 ky tu tu Web Dashboard: ").strip()
    if not pairing_code:
        logger.error("Ma ghep doi khong duoc rong")
        return 1

    cfg = load_config()
    cfg["server_host"] = host
    cfg["server_port"] = int(port)
    if public_ca:
        # Server online (vd Render) dùng chứng chỉ do CA công khai cấp và tự gia hạn định kỳ:
        # xác thực bằng bộ CA công khai + kiểm tra tên miền, không ghim fingerprint.
        ca_abs, pinned_abs = None, None
        cfg["tls_mode"] = "public_ca"
        cfg["ca_cert_path"] = ""
        cfg["pinned_cert_path"] = ""
        cfg.pop("pinned_cert_sha256", None)
    else:
        ca_abs, pinned_abs = _resolve_cert_paths(ca_cert, pinned_cert)
        cfg["tls_mode"] = "pinned"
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


# Các bước:
# 1. Khởi tạo `ArgumentParser` với nhóm chế độ loại trừ lẫn nhau và các tham số kết nối/tùy chọn.
# 2. Phân tích `argv` và điều phối theo cờ chế độ: `--enroll`, `--setup-acl`, `--install`, `--uninstall`, `--tray`, `--runtime`.
# 3. Nếu không có cờ chế độ và đang chạy ở Session 0, khởi chạy `windows_service.main`.
# 4. Ngược lại nạp cấu hình và chạy vòng lặp heartbeat skeleton cho đến khi nhận `KeyboardInterrupt`.
def main(argv: list[str] | None = None) -> int:
    """Phân tích tham số dòng lệnh và điều phối chế độ enroll, tray hoặc runtime.

    Ví dụ Input: argv=["--runtime", "--no-dns"]
    Ví dụ Output: 0 (mã thoát tiến trình khi kết thúc bình thường)
    """
    parser = argparse.ArgumentParser(description="OpenGuard Kids Unified Agent (OGKAgent.exe)")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--enroll", action="store_true", help="Ghep doi thiet bi moi")
    mode_group.add_argument("--runtime", action="store_true", help="Chay AgentRuntime")
    mode_group.add_argument("--tray", action="store_true", help="Chay Tray UI trong User Session")
    mode_group.add_argument("--setup-acl", action="store_true", help="Siet quyen ACL thu muc")
    mode_group.add_argument("--install", action="store_true", help="Cai dat Windows Service")
    mode_group.add_argument("--uninstall", action="store_true", help="Go bo Windows Service")

    parser.add_argument("--code", default="", help="Ma ghep doi 8 ky tu")
    parser.add_argument("--host", default="127.0.0.1", help="IP/Hostname Server")
    parser.add_argument("--port", type=int, default=8443, help="Cong HTTPS Server")
    parser.add_argument("--ca-cert", default="./certs/ca.crt", help="Duong dan ca.crt")
    parser.add_argument("--pinned-cert", default="./certs/server.crt", help="Duong dan server.crt")
    parser.add_argument("--device-name", default=None, help="Ten thiet bi hien thi")
    parser.add_argument(
        "--public-ca",
        action="store_true",
        help="Server dung chung chi CA cong khai (vd Render): khong ghim fingerprint",
    )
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
            public_ca=args.public_ca,
        )

    if args.setup_acl:
        from agent.core.acl_hardening import harden_agent_directories

        harden_agent_directories()
        return 0

    if args.install:
        from agent.service.install_service import install_and_start_service

        install_and_start_service()
        return 0

    if args.uninstall:
        from agent.service.install_service import uninstall_service

        uninstall_service()
        return 0

    if args.tray:
        from agent.tray.tray_app import main as tray_main

        tray_main()
        return 0

    if args.runtime:
        from agent.service.agent_runtime import main as runtime_main

        runtime_main(["--no-dns"] if args.no_dns else [])
        return 0

    from agent.core.session_lock_monitor import is_session_zero

    if is_session_zero():
        from agent.service.windows_service import main as service_main

        return service_main([])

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
