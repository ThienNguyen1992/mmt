"""Giám sát phát hiện VPN/Proxy vượt rào minh bạch và đọc log chặn của Windows Firewall."""

from __future__ import annotations

import csv
import io
import os
import re
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass

from agent.core.firewall.rule_manager import default_netsh_runner
from agent.core.logger import get_logger

logger = get_logger("firewall.vpn_proxy_detect")

# Đường dẫn mặc định tới tệp nhật ký gói tin bị chặn của Windows Defender Firewall.
DEFAULT_PFIREWALL_LOG_PATH = os.path.join(
    os.environ.get("SystemRoot", r"C:\Windows"),
    "System32",
    "LogFiles",
    "Firewall",
    "pfirewall.log",
)

# Từ khóa nhận diện các card mạng ảo VPN thường dùng để né lọc DNS/Firewall.
VPN_ADAPTER_KEYWORDS: tuple[str, ...] = (
    "wintun",
    "wireguard",
    "tap-windows",
    "openvpn",
    "tailscale",
    "nordlynx",
    "cloudflare warp",
    "protonvpn",
)

# Danh sách tên tiến trình ứng dụng VPN/Proxy phổ biến cần cảnh báo minh bạch.
PROXY_PROCESS_NAMES: tuple[str, ...] = (
    "openvpn.exe",
    "wireguard.exe",
    "tailscaled.exe",
    "warp-svc.exe",
    "tor.exe",
    "proxifier.exe",
    "clash.exe",
    "v2ray.exe",
    "xray.exe",
)


@dataclass(frozen=True)
class BypassFinding:
    """Thông tin phát hiện card VPN hoặc tiến trình proxy (cảnh báo minh bạch, không rootkit)."""

    kind: str
    name: str
    details: str = ""


# Các bước:
# 1. Duyệt từng dòng trong `output` để tìm các giao diện đang ở trạng thái kết nối (`connected` / `đã kết nối`).
# 2. Kiểm tra từ khóa `VPN_ADAPTER_KEYWORDS`, tách tên card mạng, loại trùng lặp và trả về danh sách `BypassFinding`.
def parse_vpn_adapters_output(output: str) -> list[BypassFinding]:
    """Phân tích đầu ra lệnh ``netsh interface show interface`` để tìm card VPN đang kết nối.

    Ví dụ Input: output="Enabled  Connected  Dedicated  WireGuard Tunnel"
    Ví dụ Output: [BypassFinding(kind="vpn_adapter", name="WireGuard Tunnel", ...)]
    """
    findings: list[BypassFinding] = []
    seen: set[str] = set()
    for line in output.splitlines():
        lowered = line.lower()
        is_connected = bool(
            re.search(r"\bconnected\b", lowered)
            or ("đã kết nối" in lowered and "ngắt" not in lowered)
        )
        if not is_connected:
            continue
        for kw in VPN_ADAPTER_KEYWORDS:
            if kw in lowered:
                parts = line.split()
                adapter_name = " ".join(parts[3:]) if len(parts) >= 4 else line.strip()
                if adapter_name not in seen:
                    seen.add(adapter_name)
                    findings.append(
                        BypassFinding(
                            kind="vpn_adapter",
                            name=adapter_name,
                            details=f"matched:{kw}",
                        )
                    )
                break
    return findings


# Các bước:
# 1. Chạy `netsh interface show interface` qua `runner`; trả về `[]` nếu mã thoát khác 0.
# 2. Phân tích đầu ra bằng `parse_vpn_adapters_output(out)` và trả về danh sách phát hiện.
def scan_vpn_adapters(
    runner: Callable[[list[str]], tuple[int, str, str]] = default_netsh_runner,
) -> list[BypassFinding]:
    """Quét các giao diện mạng đang hoạt động để phát hiện card ảo VPN (Wintun/WireGuard/...).

    Ví dụ Input: runner=default_netsh_runner
    Ví dụ Output: [BypassFinding(kind="vpn_adapter", name="Tailscale", details="matched:tailscale")]
    """
    rc, out, _err = runner(["interface", "show", "interface"])
    if rc != 0:
        return []
    return parse_vpn_adapters_output(out)


# Các bước:
# 1. Chuẩn hóa từng tên tiến trình về chữ thường và đối chiếu với tập `PROXY_PROCESS_NAMES`.
# 2. Loại trùng lặp và tạo danh sách `BypassFinding(kind="proxy_process", ...)`.
def parse_proxy_process_names(process_names: list[str]) -> list[BypassFinding]:
    """Lọc danh sách tên tiến trình đang chạy với danh sách VPN/Proxy đã biết.

    Ví dụ Input: process_names=["chrome.exe", "xray.exe"]
    Ví dụ Output: [BypassFinding(kind="proxy_process", name="xray.exe", details="running")]
    """
    findings: list[BypassFinding] = []
    seen: set[str] = set()
    known = set(PROXY_PROCESS_NAMES)
    for proc_name in process_names:
        norm = proc_name.strip().lower()
        if norm in known and norm not in seen:
            seen.add(norm)
            findings.append(BypassFinding(kind="proxy_process", name=norm, details="running"))
    return findings


# Các bước:
# 1. Chạy `tasklist /FO CSV /NH` để lấy danh sách tiến trình đang chạy (trả về `[]` nếu lỗi OSError).
# 2. Đọc cột tên tiến trình từ CSV và lọc bằng `parse_proxy_process_names`.
def scan_proxy_processes() -> list[BypassFinding]:
    """Kiểm tra các tiến trình Windows đang chạy bằng lệnh ``tasklist /FO CSV /NH``.

    Ví dụ Input: Không có tham số.
    Ví dụ Output: [BypassFinding(kind="proxy_process", name="clash.exe", details="running")]
    """
    try:
        proc = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
    except OSError as exc:
        logger.debug("tasklist loi khi quet proxy process: %s", exc)
        return []

    names: list[str] = []
    for row in csv.reader(io.StringIO(proc.stdout or "")):
        if row:
            names.append(row[0])
    return parse_proxy_process_names(names)


# Các bước:
# 1. Gọi `scan_vpn_adapters(runner=runner)` và cộng gộp kết quả với `scan_proxy_processes()`.
def scan_bypass_attempts(
    runner: Callable[[list[str]], tuple[int, str, str]] = default_netsh_runner,
) -> list[BypassFinding]:
    """Quét đồng thời cả card mạng VPN và tiến trình proxy đang chạy.

    Ví dụ Input: runner=default_netsh_runner
    Ví dụ Output: [BypassFinding(kind="vpn_adapter", ...), BypassFinding(kind="proxy_process", ...)]
    """
    return scan_vpn_adapters(runner=runner) + scan_proxy_processes()


class VpnProxyMonitor:
    """Luồng nền định kỳ quét VPN/Proxy và chỉ gọi callback khi có phát hiện mới."""

    # Các bước:
    # 1. Lưu callback `on_detect`, chu kỳ quét `interval_sec` và hàm quét `_scanner`.
    # 2. Khởi tạo `_stop_event`, `_thread` và tập `_last_keys` để chống báo trùng lặp.
    def __init__(
        self,
        on_detect: Callable[[list[BypassFinding]], None],
        interval_sec: float = 15.0,
        scanner: Callable[[], list[BypassFinding]] = scan_bypass_attempts,
    ) -> None:
        """Khởi tạo bộ giám sát VPN/Proxy với callback xử lý, chu kỳ quét và hàm quét.

        Ví dụ Input: on_detect=cb, interval_sec=15.0
        Ví dụ Output: VpnProxyMonitor(interval_sec=15.0, ...)
        """
        self.on_detect = on_detect
        self.interval_sec = float(interval_sec)
        self._scanner = scanner
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_keys: set[tuple[str, str]] = set()

    # Các bước:
    # 1. Gọi `self._scanner()` và lọc các phát hiện mới chưa có trong `self._last_keys`.
    # 2. Cập nhật `self._last_keys`; nếu có phát hiện mới thì gọi `self.on_detect(new_findings)` và trả về.
    def scan_once(self) -> list[BypassFinding]:
        """Thực hiện một lượt quét và chỉ báo những phát hiện mới chưa thấy ở lần trước.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: [BypassFinding(kind="proxy_process", name="tor.exe", details="running")]
        """
        findings = self._scanner()
        current_keys = {(f.kind, f.name) for f in findings}
        new_findings = [f for f in findings if (f.kind, f.name) not in self._last_keys]
        self._last_keys = current_keys
        if new_findings:
            self.on_detect(new_findings)
        return new_findings

    # Các bước:
    # 1. Xóa cờ `_stop_event` và khởi chạy luồng daemon `self._loop`.
    def start(self) -> None:
        """Khởi chạy luồng nền định kỳ giám sát VPN và Proxy.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="VpnProxyMonitor")
        self._thread.start()

    # Các bước:
    # 1. Lặp cho tới khi `_stop_event` được bật: gọi `scan_once()`, bắt ngoại lệ ghi log cảnh báo và chờ `interval_sec`.
    def _loop(self) -> None:
        """Vòng lặp định kỳ gọi ``scan_once`` cho đến khi nhận tín hiệu dừng.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        while not self._stop_event.is_set():
            try:
                self.scan_once()
            except Exception as exc:
                logger.warning("VpnProxyMonitor loi: %s", exc)
            self._stop_event.wait(self.interval_sec)

    # Các bước:
    # 1. Bật `_stop_event` và chờ luồng nền kết thúc tối đa 3 giây.
    def stop(self) -> None:
        """Dừng luồng nền giám sát VPN/Proxy và chờ luồng kết thúc.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: None
        """
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=3.0)


# Các bước:
# 1. Chạy 3 lệnh `netsh advfirewall set allprofiles logging` để bật `droppedconnections`, đặt `filename` và `maxfilesize`.
# 2. Nếu có lệnh trả về `rc != 0` thì ghi log cảnh báo và trả về False; ngược lại trả về True.
def enable_firewall_drop_logging(
    runner: Callable[[list[str]], tuple[int, str, str]] = default_netsh_runner,
    log_path: str = DEFAULT_PFIREWALL_LOG_PATH,
    max_size_kb: int = 4096,
) -> bool:
    """Bật ghi nhật ký các kết nối bị chặn của Windows Firewall vào ``pfirewall.log``.

    Ví dụ Input: log_path="C:\\Windows\\System32\\LogFiles\\Firewall\\pfirewall.log",
                 max_size_kb=4096
    Ví dụ Output: True
    """
    cmds = [
        ["advfirewall", "set", "allprofiles", "logging", "droppedconnections", "enable"],
        ["advfirewall", "set", "allprofiles", "logging", "filename", log_path],
        ["advfirewall", "set", "allprofiles", "logging", "maxfilesize", str(int(max_size_kb))],
    ]
    for cmd in cmds:
        rc, _out, err = runner(cmd)
        if rc != 0:
            logger.warning("Khong the bat Windows Firewall drop logging: %s", err.strip())
            return False
    return True


# Các bước:
# 1. Chạy `netsh advfirewall set allprofiles logging droppedconnections disable` và trả về `rc == 0`.
def disable_firewall_drop_logging(
    runner: Callable[[list[str]], tuple[int, str, str]] = default_netsh_runner,
) -> bool:
    """Tắt ghi nhật ký các kết nối bị chặn trên Windows Firewall.

    Ví dụ Input: runner=default_netsh_runner
    Ví dụ Output: True
    """
    rc, _out, _err = runner(
        ["advfirewall", "set", "allprofiles", "logging", "droppedconnections", "disable"]
    )
    return rc == 0


# Các bước:
# 1. Duyệt từng dòng trong `text`, bỏ dòng trống/chú thích `#` và chỉ giữ các dòng có hành động `DROP`.
# 2. Lọc theo `dst_ports` và trích xuất timestamp, protocol, `src_ip`, `dst_ip`, `dst_port`.
def parse_pfirewall_drop_lines(
    text: str,
    dst_ports: tuple[int, ...] = (53, 853, 443),
) -> list[dict[str, str | int]]:
    """Phân tích các dòng DROP trong ``pfirewall.log`` khớp cổng đích DNS/DoT/DoH.

    Ví dụ Input: text="2026-01-01 10:00:00 DROP UDP 192.168.1.5 8.8.8.8 51234 53 60 -"
    Ví dụ Output: [{"timestamp": "2026-01-01 10:00:00", "action": "DROP", "dst_port": 53, ...}]
    """
    target_ports = {int(p) for p in dst_ports}
    records: list[dict[str, str | int]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        # Các cột chuẩn định dạng W3C pfirewall.log:
        # date(0) time(1) action(2) protocol(3) src-ip(4) dst-ip(5) src-port(6) dst-port(7) ...
        if len(parts) < 8 or parts[2].upper() != "DROP":
            continue
        try:
            dst_port = int(parts[7])
        except ValueError:
            continue
        if dst_port not in target_ports:
            continue
        records.append(
            {
                "timestamp": f"{parts[0]} {parts[1]}",
                "action": "DROP",
                "protocol": parts[3],
                "src_ip": parts[4],
                "dst_ip": parts[5],
                "dst_port": dst_port,
            }
        )
    return records


# Các bước:
# 1. Kiểm tra `log_path` tồn tại; đọc tệp và phân tích bằng `parse_pfirewall_drop_lines`.
# 2. Trả về tối đa `limit` bản ghi cuối cùng (hoặc `[]` nếu thiếu tệp/lỗi đọc).
def read_recent_dropped_dns_logs(
    log_path: str = DEFAULT_PFIREWALL_LOG_PATH,
    limit: int = 50,
) -> list[dict[str, str | int]]:
    """Đọc tối đa ``limit`` bản ghi DROP DNS/DoT/DoH gần nhất từ tệp ``pfirewall.log``.

    Ví dụ Input: log_path="C:\\Windows\\System32\\LogFiles\\Firewall\\pfirewall.log", limit=50
    Ví dụ Output: [{"timestamp": "...", "action": "DROP", "dst_ip": "8.8.8.8", "dst_port": 53}]
    """
    if not os.path.exists(log_path):
        return []
    try:
        with open(log_path, encoding="utf-8", errors="ignore") as f:
            records = parse_pfirewall_drop_lines(f.read())
    except OSError:
        return []
    return records[-max(1, int(limit)) :]
