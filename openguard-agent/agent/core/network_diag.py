"""Chẩn đoán mạng tầng L2/L3/L4 cục bộ (ARP, ICMP Ping, Gateway, Server TCP) (OGK-095)."""

from __future__ import annotations

import ipaddress
import re
import socket
import subprocess
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from agent.core.config import load_config
from agent.core.network_constants import HTTPS_API_PORT, LOOPBACK_IP

# Biểu thức chính quy trích xuất IP gateway mặc định từ lệnh `route print 0.0.0.0`
_ROUTE_ZERO_RE = re.compile(
    r"^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(\d{1,3}(?:\.\d{1,3}){3})\s+\S+\s+\d+\s*$",
    re.MULTILINE,
)
# Biểu thức chính quy trích xuất IP Default Gateway từ đầu ra lệnh `ipconfig` (Anh/Việt)
_IPCONFIG_GW_RE = re.compile(
    r"(?:Default Gateway|Cổng mặc định)[^:\n]*:\s*(\d{1,3}(?:\.\d{1,3}){3})",
    re.IGNORECASE,
)
# Biểu thức chính quy lấy tỷ lệ % mất gói tin từ kết quả lệnh `ping`
_PING_LOSS_RE = re.compile(r"\((\d+)\s*%\s*(?:loss|mất)", re.IGNORECASE)
# Biểu thức chính quy lấy độ trễ trung bình (ms) từ kết quả lệnh `ping`
_PING_AVG_RE = re.compile(r"(?:Average|Trung bình)\s*=\s*(\d+)\s*ms", re.IGNORECASE)
# Biểu thức chính quy lấy số gói tin đã nhận từ kết quả lệnh `ping`
_PING_RCVD_RE = re.compile(r"(?:Received|Đã nhận)\s*=\s*(\d+)", re.IGNORECASE)
# Biểu thức chính quy phân tích từng dòng IP - MAC - loại bản ghi trong bảng `arp -a`
_ARP_ENTRY_RE = re.compile(
    r"^\s*(\d{1,3}(?:\.\d{1,3}){3})\s+([0-9a-fA-F]{2}(?:[:-][0-9a-fA-F]{2}){5})\s+(\S+)\s*$"
)


def parse_default_gateway_from_route(output: str) -> str | None:
    """Trích xuất địa chỉ IPv4 của gateway mặc định từ output `route print` hoặc `ipconfig`.

    Ví dụ Input: output="0.0.0.0 0.0.0.0 192.168.1.1 192.168.1.10 25"
    Ví dụ Output: "192.168.1.1"
    """
    match = _ROUTE_ZERO_RE.search(output)
    if match:
        return match.group(1)
    ipcfg_match = _IPCONFIG_GW_RE.search(output)
    if ipcfg_match:
        return ipcfg_match.group(1)
    return None


def get_default_gateway_ip() -> str | None:
    """Tự động phát hiện địa chỉ IP Default Gateway đang hoạt động trên Windows.

    Ví dụ Output: "192.168.1.1" (hoặc None nếu không tìm thấy gateway)
    """
    proc = subprocess.run(
        ["route", "print", "0.0.0.0"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=5,
        check=False,
    )
    gw = parse_default_gateway_from_route(proc.stdout)
    if gw:
        return gw
    ipcfg = subprocess.run(
        ["ipconfig"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=5,
        check=False,
    )
    return parse_default_gateway_from_route(ipcfg.stdout)


def parse_ping_output(text: str) -> dict[str, Any]:
    """Phân tích đầu ra lệnh `ping` tiếng Anh hoặc tiếng Việt thành reachable/loss/avg_ms.

    Ví dụ Input: text="Packets: Sent = 1, Received = 1 (0% loss), Average = 12ms"
    Ví dụ Output: {"reachable": True, "loss_pct": 0.0, "avg_ms": 12.0}
    """
    loss_match = _PING_LOSS_RE.search(text)
    avg_match = _PING_AVG_RE.search(text)
    rcvd_match = _PING_RCVD_RE.search(text)

    loss_pct = float(loss_match.group(1)) if loss_match else None
    avg_ms = float(avg_match.group(1)) if avg_match else None
    received = int(rcvd_match.group(1)) if rcvd_match else None

    if received is not None:
        reachable = received > 0
    elif loss_pct is not None:
        reachable = loss_pct < 100.0
    else:
        reachable = avg_ms is not None

    return {
        "reachable": reachable,
        "loss_pct": loss_pct,
        "avg_ms": avg_ms,
    }


def ping_host(host: str, count: int = 1, timeout_ms: int = 500) -> dict[str, Any]:
    """Chạy ICMP ping tới `host` và trả về trạng thái kết nối, tỷ lệ mất gói và RTT.

    Ví dụ Input: host="8.8.8.8", count=1, timeout_ms=500
    Ví dụ Output: {"reachable": True, "loss_pct": 0.0, "avg_ms": 15.0, "host": "8.8.8.8"}
    """
    proc = subprocess.run(
        ["ping", "-n", str(count), "-w", str(timeout_ms), host],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=max(2, int(count) + 1),
        check=False,
    )
    parsed = parse_ping_output(proc.stdout)
    parsed["host"] = host
    return parsed


def check_tcp_port(host: str, port: int, timeout_sec: float = 0.5) -> dict[str, Any]:
    """Kiểm tra kết nối TCP tầng L4 tới `(host, port)` và đo độ trễ bắt tay kết nối.

    Ví dụ Input: host="127.0.0.1", port=8443, timeout_sec=0.5
    Ví dụ Output: {"host": "127.0.0.1", "port": 8443, "reachable": True, "rtt_ms": 1.2, ...}
    """
    start = time.perf_counter()
    try:
        with socket.create_connection((host, int(port)), timeout=timeout_sec):
            rtt_ms = (time.perf_counter() - start) * 1000.0
        return {
            "host": host,
            "port": int(port),
            "reachable": True,
            "rtt_ms": round(rtt_ms, 2),
            "error": None,
        }
    except OSError as exc:
        return {
            "host": host,
            "port": int(port),
            "reachable": False,
            "rtt_ms": None,
            "error": str(exc),
        }


def parse_arp_table(output: str) -> list[dict[str, str]]:
    """Phân tích đầu ra lệnh `arp -a` trên Windows thành danh sách dict IP, MAC và type.

    Ví dụ Input: output="  192.168.1.1           aa-bb-cc-dd-ee-ff     dynamic"
    Ví dụ Output: [{"ip": "192.168.1.1", "mac": "aa-bb-cc-dd-ee-ff", "type": "dynamic"}]
    """
    entries: list[dict[str, str]] = []
    for line in output.splitlines():
        match = _ARP_ENTRY_RE.match(line)
        if match:
            entries.append(
                {
                    "ip": match.group(1),
                    "mac": match.group(2).lower(),
                    "type": match.group(3).lower(),
                }
            )
    return entries


def get_arp_table() -> list[dict[str, str]]:
    """Đọc bảng hàng xóm L2 ARP cục bộ bằng lệnh `arp -a`.

    Ví dụ Output: [{"ip": "192.168.1.1", "mac": "aa-bb-cc-dd-ee-ff", "type": "dynamic"}]
    """
    proc = subprocess.run(
        ["arp", "-a"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=5,
        check=False,
    )
    return parse_arp_table(proc.stdout)


# Kiểm tra hai địa chỉ IPv4 có cùng subnet không (bài "Địa chỉ IP & chia subnet"):
# 1. Ghép IP thứ nhất với subnet mask để lấy NetID (IP AND mask), không bắt buộc IP là địa chỉ mạng.
# 2. Trả True nếu IP thứ hai nằm trong mạng đó, False nếu khác mạng hoặc dữ liệu không hợp lệ.
def is_same_subnet(ip_a: str, ip_b: str, netmask: str) -> bool:
    """Cho biết hai IPv4 có cùng NetID theo subnet mask hay không.

    Ví dụ Input: ip_a="172.20.160.5", ip_b="172.20.160.1", netmask="255.255.240.0"
    Ví dụ Output: True
    """
    try:
        network = ipaddress.IPv4Network(f"{ip_a}/{netmask}", strict=False)
        return ipaddress.IPv4Address(ip_b) in network
    except ValueError:
        return False


# Đọc danh sách địa chỉ IPv4 + subnet mask của các card mạng cục bộ bằng psutil:
# 1. Duyệt `psutil.net_if_addrs()`, chỉ giữ bản ghi họ AF_INET có địa chỉ và netmask.
# 2. Trả [] nếu không đọc được (thiếu psutil hoặc lỗi hệ điều hành), không ném ngoại lệ.
def _read_ipv4_interfaces() -> list[dict[str, str]]:
    """Liệt kê IPv4 và netmask của từng card mạng.

    Ví dụ Output: [{"interface": "Ethernet", "ip": "172.20.160.5", "netmask": "255.255.240.0"}]
    """
    try:
        import psutil

        result: list[dict[str, str]] = []
        for name, addrs in psutil.net_if_addrs().items():
            for addr in addrs:
                if addr.family == socket.AF_INET and addr.address and addr.netmask:
                    result.append({"interface": name, "ip": addr.address, "netmask": addr.netmask})
        return result
    except Exception:
        return []


# Phân tích subnet của máy trẻ so với gateway và máy chủ OpenGuard:
# 1. Tìm card mạng có subnet chứa default gateway, lấy IP cục bộ, netmask và địa chỉ mạng (CIDR).
# 2. Nếu máy chủ là một IPv4 (không phải loopback) thì so sánh xem có cùng subnet với máy này không.
# 3. Trả None khi không có gateway hoặc không tìm được card mạng phù hợp.
def analyze_subnet(
    gateway_ip: str | None,
    server_host: str | None,
    interfaces_fn: Callable[[], list[dict[str, str]]] = _read_ipv4_interfaces,
) -> dict[str, Any] | None:
    """Tính NetID của mạng cục bộ và cho biết máy chủ có nằm cùng subnet hay không.

    Ví dụ Input: gateway_ip="172.20.160.1", server_host="172.20.160.1"
    Ví dụ Output: {"interface": "Ethernet", "local_ip": "172.20.160.5",
                   "netmask": "255.255.240.0", "network": "172.20.160.0/20",
                   "server_same_subnet": True}
    """
    if not gateway_ip:
        return None
    for item in interfaces_fn():
        if not is_same_subnet(item["ip"], gateway_ip, item["netmask"]):
            continue
        network = ipaddress.IPv4Network(f"{item['ip']}/{item['netmask']}", strict=False)
        same: bool | None = None
        try:
            server_ip = ipaddress.IPv4Address(str(server_host))
            if not server_ip.is_loopback:
                same = server_ip in network
        except ValueError:
            same = None  # server_host là tên máy, không phải IPv4 → không so sánh được
        return {
            "interface": item["interface"],
            "local_ip": item["ip"],
            "netmask": item["netmask"],
            "network": str(network),
            "server_same_subnet": same,
        }
    return None


# Tra MAC của gateway trong bảng ARP (tầng liên kết dữ liệu): trả None nếu chưa có bản ghi.
def find_gateway_mac(gateway_ip: str | None, arp_entries: list[dict[str, str]]) -> str | None:
    """Tìm địa chỉ MAC ứng với IP gateway trong danh sách bản ghi ARP.

    Ví dụ Input: gateway_ip="192.168.1.1", arp_entries=[{"ip": "192.168.1.1", "mac": "aa-bb-.."}]
    Ví dụ Output: "aa-bb-cc-dd-ee-ff"
    """
    if not gateway_ip:
        return None
    for entry in arp_entries:
        if entry.get("ip") == gateway_ip:
            return entry.get("mac")
    return None


def classify_connectivity(gateway_ok: bool, internet_ok: bool, server_ok: bool) -> str:
    """Phân loại vùng lỗi kết nối tổng thể dựa trên kết quả thăm dò Gateway, WAN và Server.

    Ví dụ Input: gateway_ok=True, internet_ok=True, server_ok=False
    Ví dụ Output: "server_down"
    """
    if not gateway_ok:
        return "lan_down"
    if not internet_ok:
        return "wan_down"
    if not server_ok:
        return "server_down"
    return "healthy"


def _resolve_server_target(
    server_host: str | None,
    server_port: int | None,
) -> tuple[str, int]:
    """Xác định cặp `(host, port)` của máy chủ cần kiểm tra từ tham số hoặc `agent_config`.

    Ví dụ Input: server_host=None, server_port=None
    Ví dụ Output: ("127.0.0.1", 8443)
    """
    if server_host is not None and server_port is not None:
        return server_host, int(server_port)
    try:
        cfg = load_config()
    except OSError:
        cfg = {}
    host = server_host or str(cfg.get("server_host") or LOOPBACK_IP)
    port = int(server_port if server_port is not None else cfg.get("server_port") or HTTPS_API_PORT)
    return host, port


def run_full_diagnostics(
    server_host: str | None = None,
    server_port: int | None = None,
    gateway_fn: Callable[[], str | None] = get_default_gateway_ip,
    ping_fn: Callable[[str], dict[str, Any]] = ping_host,
    tcp_fn: Callable[[str, int], dict[str, Any]] = check_tcp_port,
    arp_fn: Callable[[], list[dict[str, str]]] = get_arp_table,
    subnet_fn: Callable[[str | None, str], dict[str, Any] | None] = analyze_subnet,
) -> dict[str, Any]:
    """Chạy song song các phép đo Gateway ICMP, WAN ICMP, Server TCP và đọc bảng ARP.

    Ví dụ Input: server_host="127.0.0.1", server_port=8443
    Ví dụ Output: {"status": "healthy", "gateway_ip": "192.168.1.1", "arp_entries": [...]}
    """
    host, port = _resolve_server_target(server_host, server_port)
    gateway_ip = gateway_fn()

    with ThreadPoolExecutor(max_workers=4) as pool:
        gw_fut = pool.submit(ping_fn, gateway_ip) if gateway_ip else None
        wan_fut = pool.submit(ping_fn, "8.8.8.8")
        srv_fut = pool.submit(tcp_fn, host, port)
        arp_fut = pool.submit(arp_fn)

        gateway_probe = (
            gw_fut.result()
            if gw_fut is not None
            else {"host": None, "reachable": False, "loss_pct": 100.0, "avg_ms": None}
        )
        internet_probe = wan_fut.result()
        server_probe = srv_fut.result()
        arp_entries = arp_fut.result()

    status = classify_connectivity(
        gateway_ok=bool(gateway_probe.get("reachable")),
        internet_ok=bool(internet_probe.get("reachable")),
        server_ok=bool(server_probe.get("reachable")),
    )
    return {
        "status": status,
        "gateway_ip": gateway_ip,
        "gateway_probe": gateway_probe,
        "internet_probe": internet_probe,
        "server_probe": server_probe,
        "arp_entries": arp_entries,
        "gateway_mac": find_gateway_mac(gateway_ip, arp_entries),
        "subnet": subnet_fn(gateway_ip, host),
    }
