"""Trình quản lý rule Windows Defender Firewall (netsh advfirewall) có tính lũy đẳng (OGK-102)."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass

from agent.core.logger import get_logger

logger = get_logger("firewall.rule_manager")

# Tiền tố chuẩn gắn cho mọi rule Windows Firewall do OpenGuard Kids tạo ra.
RULE_PREFIX = "OpenGuardKids_"
# Biểu thức chính quy tách tên rule từ kết quả lệnh ``netsh show rule`` (Anh/Việt).
_RULE_NAME_LINE_RE = re.compile(
    r"^\s*(?:Rule Name|Tên quy tắc)\s*:\s*(.+?)\s*$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class FirewallRuleSpec:
    """Đặc tả khai báo cho một rule trong Windows Firewall (advfirewall)."""

    name: str
    direction: str = "out"
    action: str = "block"
    protocol: str = "ANY"
    remote_port: str | None = None
    local_port: str | None = None
    remote_ip: str | None = None
    local_ip: str | None = None
    program: str | None = None
    profile: str = "any"
    description: str = ""

    # Các bước:
    # 1. Nếu `self.name` đã bắt đầu bằng `RULE_PREFIX` thì trả về nguyên bản.
    # 2. Ngược lại ghép `RULE_PREFIX` vào trước `self.name`.
    @property
    def full_name(self) -> str:
        """Trả về tên đầy đủ của rule kèm tiền tố ``OpenGuardKids_``.

        Ví dụ Input: FirewallRuleSpec(name="BlockDNS_UDP53_Outbound")
        Ví dụ Output: "OpenGuardKids_BlockDNS_UDP53_Outbound"
        """
        if self.name.startswith(RULE_PREFIX):
            return self.name
        return f"{RULE_PREFIX}{self.name}"


# Các bước:
# 1. Chạy `subprocess.run(["netsh", *args], ...)` với timeout 10 giây.
# 2. Trả về bộ `(returncode, stdout, stderr)`.
def default_netsh_runner(args: list[str]) -> tuple[int, str, str]:
    """Thực thi lệnh ``netsh`` với danh sách tham số và trả về ``(returncode, stdout, stderr)``.

    Ví dụ Input: args=["advfirewall", "firewall", "show", "rule", "name=OpenGuardKids_Test"]
    Ví dụ Output: (0, "Rule Name: OpenGuardKids_Test\\n...", "")
    """
    proc = subprocess.run(
        ["netsh", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
        check=False,
    )
    return proc.returncode, proc.stdout or "", proc.stderr or ""


# Các bước:
# 1. Khởi tạo danh sách tham số `netsh advfirewall firewall add rule` với tên, hướng, hành động, giao thức và profile.
# 2. Bổ sung `remoteport`, `localport` (nếu TCP/UDP), `remoteip`, `localip`, `program` và `description` khi có cấu hình.
def build_add_rule_args(spec: FirewallRuleSpec) -> list[str]:
    """Tạo danh sách tham số cho lệnh ``netsh advfirewall firewall add rule ...``.

    Ví dụ Input: spec=FirewallRuleSpec(name="Block53", protocol="UDP", remote_port="53")
    Ví dụ Output: ["advfirewall", "firewall", "add", "rule", "name=OpenGuardKids_Block53", ...]
    """
    args = [
        "advfirewall",
        "firewall",
        "add",
        "rule",
        f"name={spec.full_name}",
        f"dir={spec.direction.lower()}",
        f"action={spec.action.lower()}",
        f"protocol={spec.protocol.upper()}",
        f"profile={spec.profile.lower()}",
        "enable=yes",
    ]
    if spec.remote_port and spec.protocol.upper() in ("TCP", "UDP"):
        args.append(f"remoteport={spec.remote_port}")
    if spec.local_port and spec.protocol.upper() in ("TCP", "UDP"):
        args.append(f"localport={spec.local_port}")
    if spec.remote_ip:
        args.append(f"remoteip={spec.remote_ip}")
    if spec.local_ip:
        args.append(f"localip={spec.local_ip}")
    if spec.program:
        args.append(f"program={spec.program}")
    if spec.description:
        args.append(f"description={spec.description}")
    return args


# Các bước:
# 1. Trả về danh sách tham số `netsh advfirewall firewall delete rule` cho `full_name`.
def build_delete_rule_args(full_name: str) -> list[str]:
    """Tạo danh sách tham số cho lệnh ``netsh advfirewall firewall delete rule ...``.

    Ví dụ Input: full_name="OpenGuardKids_BlockDNS_UDP53_Outbound"
    Ví dụ Output: ["advfirewall", "firewall", "delete", "rule", "name=OpenGuardKids_..."]
    """
    return ["advfirewall", "firewall", "delete", "rule", f"name={full_name}"]


# Các bước:
# 1. Duyệt từng dòng đầu ra `netsh`, khớp biểu thức `_RULE_NAME_LINE_RE` để lấy tên rule.
# 2. Lọc các tên bắt đầu bằng `prefix`, loại trùng lặp và trả về danh sách.
def parse_ogk_rule_names(netsh_show_output: str, prefix: str = RULE_PREFIX) -> list[str]:
    """Trích xuất danh sách tên rule duy nhất bắt đầu bằng ``prefix`` từ đầu ra ``netsh``.

    Ví dụ Input: netsh_show_output="Rule Name: OpenGuardKids_A\\nRule Name: OtherRule"
    Ví dụ Output: ["OpenGuardKids_A"]
    """
    found: list[str] = []
    seen: set[str] = set()
    for line in netsh_show_output.splitlines():
        match = _RULE_NAME_LINE_RE.match(line)
        if not match:
            continue
        rule_name = match.group(1).strip()
        if rule_name.startswith(prefix) and rule_name not in seen:
            seen.add(rule_name)
            found.append(rule_name)
    return found


class FirewallRuleManager:
    """Quản lý rule Windows Firewall ``OpenGuardKids_`` và hỗ trợ rollback giao dịch."""

    # Các bước:
    # 1. Lưu hàm chạy lệnh `runner`, tiền tố `prefix` và khởi tạo danh sách `_applied_names`.
    def __init__(
        self,
        runner: Callable[[list[str]], tuple[int, str, str]] = default_netsh_runner,
        prefix: str = RULE_PREFIX,
    ) -> None:
        """Khởi tạo trình quản lý Firewall với hàm chạy lệnh ``netsh`` và tiền tố tên rule.

        Ví dụ Input: runner=default_netsh_runner, prefix="OpenGuardKids_"
        Ví dụ Output: FirewallRuleManager(prefix="OpenGuardKids_")
        """
        self._runner = runner
        self.prefix = prefix
        self._applied_names: list[str] = []

    # Các bước:
    # 1. Nếu `name` đã có `self.prefix` thì giữ nguyên; ngược lại thêm `self.prefix` vào đầu.
    def _normalize_name(self, name: str) -> str:
        """Đảm bảo tên rule luôn bắt đầu bằng ``self.prefix``.

        Ví dụ Input: name="BlockDoT"
        Ví dụ Output: "OpenGuardKids_BlockDoT"
        """
        if name.startswith(self.prefix):
            return name
        return f"{self.prefix}{name}"

    # Các bước:
    # 1. Chuẩn hóa tên rule và chạy lệnh `netsh advfirewall firewall show rule`.
    # 2. Trả về True nếu mã thoát `rc == 0`.
    def rule_exists(self, name: str) -> bool:
        """Trả về True nếu rule ``name`` đang tồn tại trong Windows Firewall.

        Ví dụ Input: name="BlockDNS_UDP53_Outbound"
        Ví dụ Output: True
        """
        full_name = self._normalize_name(name)
        rc, _out, _err = self._runner(
            ["advfirewall", "firewall", "show", "rule", f"name={full_name}"]
        )
        return rc == 0

    # Các bước:
    # 1. Chuẩn hóa tên rule, gọi `runner` xóa rule và loại bỏ tên khỏi `_applied_names`.
    # 2. Ghi log debug nếu `rc != 0` và trả về kết quả bool.
    def delete_rule(self, name: str) -> bool:
        """Xóa một rule Firewall theo tên (trả về True nếu xóa thành công).

        Ví dụ Input: name="BlockDNS_UDP53_Outbound"
        Ví dụ Output: True
        """
        full_name = self._normalize_name(name)
        rc, _out, err = self._runner(build_delete_rule_args(full_name))
        if full_name in self._applied_names:
            self._applied_names = [n for n in self._applied_names if n != full_name]
        if rc != 0:
            logger.debug("delete_rule %s rc=%s (%s)", full_name, rc, err.strip())
            return False
        return True

    # Các bước:
    # 1. Kiểm tra nếu rule `full_name` đã tồn tại thì xóa trước để đảm bảo tính lũy đẳng.
    # 2. Chạy lệnh thêm rule mới; ghi log lỗi và trả về False nếu thất bại, ngược lại lưu vào `_applied_names`.
    def add_rule(self, spec: FirewallRuleSpec) -> bool:
        """Thêm mới hoặc thay thế lũy đẳng (idempotent) một rule trên Windows Firewall.

        Ví dụ Input: spec=FirewallRuleSpec(name="Block53", protocol="UDP", remote_port="53")
        Ví dụ Output: True
        """
        full_name = spec.full_name
        if self.rule_exists(full_name):
            self._runner(build_delete_rule_args(full_name))

        rc, out, err = self._runner(build_add_rule_args(spec))
        if rc != 0:
            logger.error("Không thể thêm rule %s: %s %s", full_name, err.strip(), out.strip())
            return False
        if full_name not in self._applied_names:
            self._applied_names.append(full_name)
        return True

    # Các bước:
    # 1. Truy vấn toàn bộ rule bằng `netsh`, trích xuất các rule có tiền tố `self.prefix` và gộp thêm `_applied_names`.
    # 2. Xóa từng rule, xóa sạch `_applied_names` và trả về tổng số rule đã xóa.
    def delete_all_ogk_rules(self) -> int:
        """Xóa toàn bộ các rule ``OpenGuardKids_*`` đang có trong Windows Firewall.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: 5 (số lượng rule đã xóa)
        """
        rc, out, _err = self._runner(["advfirewall", "firewall", "show", "rule", "name=all"])
        targets = parse_ogk_rule_names(out, prefix=self.prefix) if rc == 0 else []
        for name in list(self._applied_names):
            if name not in targets:
                targets.append(name)

        deleted = 0
        for name in targets:
            if self.delete_rule(name):
                deleted += 1
        self._applied_names.clear()
        return deleted

    # Các bước:
    # 1. Duyệt từng `spec` trong `specs` và gọi `self.add_rule(spec)`.
    # 2. Nếu có rule thất bại thì rollback (xóa ngược lại) các rule vừa thêm trong lô và trả về False.
    def apply(self, specs: list[FirewallRuleSpec]) -> bool:
        """Áp dụng lô rule theo kiểu giao dịch; tự rollback các rule vừa thêm nếu có lỗi.

        Ví dụ Input: specs=[FirewallRuleSpec(name="R1"), FirewallRuleSpec(name="R2")]
        Ví dụ Output: True
        """
        added_this_batch: list[str] = []
        for spec in specs:
            if not self.add_rule(spec):
                logger.warning(
                    "Firewall apply thất bại tại %s — rollback %d rule",
                    spec.full_name,
                    len(added_this_batch),
                )
                for added_name in reversed(added_this_batch):
                    self.delete_rule(added_name)
                return False
            added_this_batch.append(spec.full_name)
        return True

    # Các bước:
    # 1. Gọi `self.delete_all_ogk_rules()` để gỡ toàn bộ rule `OpenGuardKids_*` và trả về số lượng đã xóa.
    def teardown(self) -> int:
        """Dọn dẹp toàn bộ rule Firewall của OpenGuardKids khi dừng hoặc gỡ Agent.

        Ví dụ Input: Không có tham số.
        Ví dụ Output: 5 (số rule đã gỡ bỏ)
        """
        return self.delete_all_ogk_rules()
