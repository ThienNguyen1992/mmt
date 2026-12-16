"""Cấu hình DNS trên Windows qua netsh, lọc card mạng ảo và khôi phục DNS an toàn sau sự cố."""

from __future__ import annotations

import json
import re
import socket
import subprocess

from agent.core.local_store import get_state, set_state
from agent.core.logger import get_logger

logger = get_logger("dns.netsh_config")
# Địa chỉ loopback IPv4 của DNS Proxy cục bộ.
LOCALHOST_DNS = "127.0.0.1"
# Địa chỉ loopback IPv6 dùng để chuyển hướng truy vấn DNS IPv6 về máy cục bộ.
LOCALHOST_DNS_V6 = "::1"
# Khóa lưu trữ cấu hình DNS gốc trong local_store nhằm phục hồi khi Agent tắt đột ngột.
DNS_BACKUP_STATE_KEY = "dns_original_backup"
# Từ khóa nhận diện các card mạng ảo cần bỏ qua khi chọn card mạng Internet chính.
VIRTUAL_ADAPTER_KEYWORDS = (
    "loopback",
    "vethernet",
    "vmware",
    "virtualbox",
    "hyper-v",
    "wsl",
    "npcap",
    "tailscale",
    "wireguard",
)


# Các bước thực hiện:
# 1. Chuẩn hóa name sang chữ thường và kiểm tra có chứa từ khóa nào trong VIRTUAL_ADAPTER_KEYWORDS không.
def _is_virtual_adapter(name: str) -> bool:
    """Kiểm tra tên card mạng có chứa từ khóa của card ảo hay không.

    Ví dụ Input: name="vEthernet (WSL)"
    Ví dụ Output: True
    """
    lowered = name.strip().lower()
    return any(kw in lowered for kw in VIRTUAL_ADAPTER_KEYWORDS)


# Các bước thực hiện:
# 1. Chạy lệnh netsh với danh sách tham số args qua subprocess.run (timeout 10 giây).
# 2. Nếu returncode khác 0 thì ném RuntimeError kèm thông báo lỗi; ngược lại trả về stdout.
def _run_netsh(args: list[str]) -> str:
    """Thực thi lệnh ``netsh`` với danh sách tham số và trả về nội dung stdout.

    Ví dụ Input: args=["interface", "show", "interface"]
    Ví dụ Output: "Admin State    State          Type             Interface Name\\n..."
    """
    res = subprocess.run(
        ["netsh", *args],
        capture_output=True,
        text=True,
        timeout=10,
        encoding="utf-8",
        errors="ignore",
    )
    if res.returncode != 0:
        raise RuntimeError(f"netsh lỗi: {' '.join(args)} -> {res.stderr.strip() or res.stdout}")
    return res.stdout


# Các bước thực hiện:
# 1. Gọi PowerShell Get-NetIPConfiguration lọc card có IPv4DefaultGateway và trạng thái Up, trả về tên đầu tiên không phải card ảo.
# 2. Nếu PowerShell thất bại, fallback sang lệnh netsh interface show interface và lấy dòng có "Connected" không phải card ảo.
def get_active_interface_name() -> str | None:
    """Chọn tên card mạng đang kết nối Internet có Default Gateway, bỏ qua card ảo.

    Ví dụ Input: Không có tham số.
    Ví dụ Output: "Wi-Fi" (hoặc None nếu không tìm thấy card đang kết nối)
    """
    try:
        ps = (
            "Get-NetIPConfiguration | "
            "Where-Object {$_.IPv4DefaultGateway -ne $null -and $_.NetAdapter.Status -eq 'Up'} | "
            "Select-Object -ExpandProperty InterfaceAlias"
        )
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps],
            text=True,
            timeout=5,
            encoding="utf-8",
            errors="ignore",
        )
        for line in out.splitlines():
            alias = line.strip()
            if alias and not _is_virtual_adapter(alias):
                return alias
    except Exception:
        pass

    try:
        output = _run_netsh(["interface", "show", "interface"])
    except RuntimeError:
        return None
    for line in output.splitlines():
        if "Connected" in line and not _is_virtual_adapter(line):
            parts = line.split()
            if len(parts) >= 4:
                return " ".join(parts[3:])
    return None


# Các bước thực hiện:
# 1. Chạy lệnh netsh interface ip show dns cho interface_name và trích xuất toàn bộ địa chỉ IPv4 bằng regex.
def get_current_dns_servers(interface_name: str) -> list[str]:
    """Lấy danh sách địa chỉ IP máy chủ DNS IPv4 hiện tại của card mạng.

    Ví dụ Input: interface_name="Wi-Fi"
    Ví dụ Output: ["192.168.1.1", "8.8.8.8"]
    """
    output = _run_netsh(["interface", "ip", "show", "dns", interface_name])
    return re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", output)


# Các bước thực hiện:
# 1. Đọc bản sao lưu hiện có; nếu đã có cho đúng interface_name thì dừng để tránh ghi đè bằng 127.0.0.1.
# 2. Lọc bỏ LOCALHOST_DNS khỏi original_servers và lưu JSON vào local_store qua set_state.
def save_original_dns_backup(interface_name: str, original_servers: list[str]) -> None:
    """Lưu DNS gốc trước khi trỏ proxy một lần duy nhất để tránh ghi đè bằng 127.0.0.1 khi crash.

    Ví dụ Input: interface_name="Wi-Fi", original_servers=["192.168.1.1", "127.0.0.1"]
    Ví dụ Output: None (ghi JSON {"interface": "Wi-Fi", "servers": ["192.168.1.1"]} vào DB)
    """
    existing = load_saved_dns_backup()
    if existing and existing.get("interface") == interface_name:
        return
    clean_servers = [ip for ip in original_servers if ip != LOCALHOST_DNS]
    payload = json.dumps({"interface": interface_name, "servers": clean_servers})
    set_state(DNS_BACKUP_STATE_KEY, payload)


# Các bước thực hiện:
# 1. Đọc chuỗi JSON từ local_store theo khóa DNS_BACKUP_STATE_KEY.
# 2. Parse JSON và trả về dict nếu hợp lệ và có trường "interface", ngược lại trả về None.
def load_saved_dns_backup() -> dict | None:
    """Đọc bản sao lưu DNS gốc đã lưu trong ``local_store``.

    Ví dụ Input: Không có tham số.
    Ví dụ Output: {"interface": "Wi-Fi", "servers": ["192.168.1.1"]} (hoặc None)
    """
    raw = get_state(DNS_BACKUP_STATE_KEY, "")
    if not raw:
        return None
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and data.get("interface"):
            return data
    except (ValueError, TypeError):
        return None
    return None


# Các bước thực hiện:
# 1. Ghi chuỗi rỗng vào khóa DNS_BACKUP_STATE_KEY trong local_store để xóa bản sao lưu.
def clear_saved_dns_backup() -> None:
    """Xóa bản sao lưu DNS gốc sau khi đã khôi phục thành công cho card mạng.

    Ví dụ Input: Không có tham số.
    Ví dụ Output: None
    """
    set_state(DNS_BACKUP_STATE_KEY, "")


# Các bước thực hiện:
# 1. Lấy danh sách DNS hiện tại của interface_name và gọi save_original_dns_backup để sao lưu.
# 2. Chạy netsh đặt DNS IPv4 tĩnh về 127.0.0.1 và thử đặt DNS IPv6 tĩnh về ::1 (ghi warning nếu lỗi).
# 3. Trả về danh sách DNS gốc từ bản sao lưu (hoặc danh sách đã lọc LOCALHOST_DNS).
def set_dns_to_localhost(interface_name: str) -> list[str]:
    """Sao lưu DNS gốc rồi trỏ DNS IPv4 về 127.0.0.1 và DNS IPv6 về ::1.

    Ví dụ Input: interface_name="Wi-Fi"
    Ví dụ Output: ["192.168.1.1"] (danh sách DNS gốc đã sao lưu)
    """
    current = get_current_dns_servers(interface_name)
    save_original_dns_backup(interface_name, current)

    _run_netsh(["interface", "ip", "set", "dns", interface_name, "static", LOCALHOST_DNS])
    try:
        _run_netsh(
            ["interface", "ipv6", "set", "dnsservers", interface_name, "static", LOCALHOST_DNS_V6]
        )
    except Exception as exc:
        logger.warning(
            "Không trỏ được DNS IPv6 của '%s' về ::1 (DNS IPv6 nhà mạng có thể né proxy): %s",
            interface_name,
            exc,
        )
    logger.info("Đã trỏ DNS interface '%s' về %s và %s", interface_name, LOCALHOST_DNS, "::1")
    backup = load_saved_dns_backup()
    return (
        list(backup.get("servers", [])) if backup else [ip for ip in current if ip != LOCALHOST_DNS]
    )


# Các bước thực hiện:
# 1. Thử khôi phục DNS IPv6 của interface_name về chế độ DHCP.
# 2. Lọc bỏ 127.0.0.1 khỏi original_servers; nếu rỗng thì đặt DNS IPv4 về DHCP, ngược lại đặt IP đầu tiên làm static và thêm các IP còn lại.
# 3. Gọi clear_saved_dns_backup và ghi log hoàn tất.
def restore_dns(interface_name: str, original_servers: list[str]) -> None:
    """Khôi phục cấu hình DNS IPv4/IPv6 ban đầu (DHCP hoặc tĩnh) và xóa bản sao lưu.

    Ví dụ Input: interface_name="Wi-Fi", original_servers=["192.168.1.1"]
    Ví dụ Output: None
    """
    try:
        _run_netsh(["interface", "ipv6", "set", "dnsservers", interface_name, "dhcp"])
    except Exception:
        pass

    clean = [ip for ip in original_servers if ip != LOCALHOST_DNS]
    if not clean:
        _run_netsh(["interface", "ip", "set", "dns", interface_name, "dhcp"])
    else:
        _run_netsh(["interface", "ip", "set", "dns", interface_name, "static", clean[0]])
        for idx, extra in enumerate(clean[1:], start=2):
            _run_netsh(["interface", "ip", "add", "dns", interface_name, extra, f"index={idx}"])
    clear_saved_dns_backup()
    logger.info("Đã khôi phục DNS gốc cho interface '%s': %s", interface_name, clean or ["dhcp"])


# Các bước thực hiện:
# 1. Đọc bản sao lưu DNS từ load_saved_dns_backup; trả về False nếu không có.
# 2. Gọi restore_dns với interface và danh sách servers trong backup rồi trả về True.
def recover_dns_from_backup_if_needed() -> bool:
    """Khôi phục DNS nếu phiên chạy trước bị sập và còn sót bản sao lưu trong ``local_store``.

    Ví dụ Input: Không có tham số.
    Ví dụ Output: True nếu có backup và đã khôi phục, False nếu không có backup.
    """
    backup = load_saved_dns_backup()
    if not backup:
        return False
    iface = str(backup["interface"])
    servers = [str(s) for s in backup.get("servers", [])]
    restore_dns(iface, servers)
    return True


# Các bước thực hiện:
# 1. Chạy lệnh "ipconfig /flushdns" không hiện cửa sổ console (timeout 10 giây).
# 2. Ghi warning và trả về False nếu phát sinh ngoại lệ hoặc returncode != 0; ngược lại ghi log và trả về True.
def flush_os_dns_cache() -> bool:
    """Xóa cache DNS của Windows (Dnscache) để luật chặn mới có hiệu lực ngay, không chờ TTL.

    Ví dụ Input: Không có tham số
    Ví dụ Output: True nếu ``ipconfig /flushdns`` chạy thành công
    """
    try:
        res = subprocess.run(
            ["ipconfig", "/flushdns"],
            capture_output=True,
            text=True,
            timeout=10,
            encoding="utf-8",
            errors="ignore",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("Không xóa được cache DNS Windows: %s", exc)
        return False
    if res.returncode != 0:
        logger.warning("ipconfig /flushdns lỗi: %s", res.stdout.strip() or res.stderr.strip())
        return False
    logger.info("Đã xóa cache DNS Windows để áp dụng luật chặn mới")
    return True


# Các bước thực hiện:
# 1. Mở socket UDP AF_INET và thử bind vào (host, port).
# 2. Nếu gặp OSError, ném RuntimeError giải thích nguyên nhân (cổng bận hoặc thiếu quyền Admin).
def assert_dns_port_available(host: str = LOCALHOST_DNS, port: int = 53) -> None:
    """Kiểm tra cổng UDP mục tiêu có thể bind được hoặc báo lỗi rõ nguyên nhân.

    Ví dụ Input: host="127.0.0.1", port=53
    Ví dụ Output: None (hoặc ném RuntimeError nếu cổng đang bận/thiếu quyền)
    """
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.bind((host, port))
        except OSError as exc:
            raise RuntimeError(
                f"Không thể bind DNS Proxy tại {host}:{port} — "
                f"cổng đang bị chiếm (kiểm tra dịch vụ Dnscache hoặc thiếu quyền Admin): {exc}"
            ) from exc
