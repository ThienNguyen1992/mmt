"""Idempotent Windows Defender Firewall (netsh advfirewall) rule manager (OGK-102)."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass

from agent.core.logger import get_logger

logger = get_logger("firewall.rule_manager")

RULE_PREFIX = "OpenGuardKids_"
_RULE_NAME_LINE_RE = re.compile(
    r"^\s*(?:Rule Name|Tên quy tắc)\s*:\s*(.+?)\s*$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class FirewallRuleSpec:
    """Declarative specification for a Windows Firewall advfirewall rule."""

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

    @property
    def full_name(self) -> str:
        if self.name.startswith(RULE_PREFIX):
            return self.name
        return f"{RULE_PREFIX}{self.name}"


def default_netsh_runner(args: list[str]) -> tuple[int, str, str]:
    """Execute ``netsh`` with given arguments and return ``(returncode, stdout, stderr)``."""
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


def build_add_rule_args(spec: FirewallRuleSpec) -> list[str]:
    """Build ``netsh advfirewall firewall add rule ...`` argument list."""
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


def build_delete_rule_args(full_name: str) -> list[str]:
    """Build ``netsh advfirewall firewall delete rule ...`` argument list."""
    return ["advfirewall", "firewall", "delete", "rule", f"name={full_name}"]


def parse_ogk_rule_names(netsh_show_output: str, prefix: str = RULE_PREFIX) -> list[str]:
    """Extract unique ``OpenGuardKids_*`` rule names from ``netsh show rule name=all`` output."""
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
    """Manages Windows Firewall rules with ``OpenGuardKids_`` prefix and transactional rollback."""

    def __init__(
        self,
        runner: Callable[[list[str]], tuple[int, str, str]] = default_netsh_runner,
        prefix: str = RULE_PREFIX,
    ) -> None:
        self._runner = runner
        self.prefix = prefix
        self._applied_names: list[str] = []

    def _normalize_name(self, name: str) -> str:
        if name.startswith(self.prefix):
            return name
        return f"{self.prefix}{name}"

    def rule_exists(self, name: str) -> bool:
        """Return True if a rule with ``name`` exists in Windows Firewall."""
        full_name = self._normalize_name(name)
        rc, _out, _err = self._runner(
            ["advfirewall", "firewall", "show", "rule", f"name={full_name}"]
        )
        return rc == 0

    def delete_rule(self, name: str) -> bool:
        """Delete a single firewall rule by name (returns True if deleted or absent)."""
        full_name = self._normalize_name(name)
        rc, _out, err = self._runner(build_delete_rule_args(full_name))
        if full_name in self._applied_names:
            self._applied_names = [n for n in self._applied_names if n != full_name]
        if rc != 0:
            logger.debug("delete_rule %s rc=%s (%s)", full_name, rc, err.strip())
            return False
        return True

    def add_rule(self, spec: FirewallRuleSpec) -> bool:
        """Idempotently add or replace one firewall rule."""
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

    def delete_all_ogk_rules(self) -> int:
        """Remove every ``OpenGuardKids_*`` rule present in Windows Firewall."""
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

    def apply(self, specs: list[FirewallRuleSpec]) -> bool:
        """Apply rules transactionally; roll back newly added rules if any step fails."""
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

    def teardown(self) -> int:
        """Clean up all OpenGuardKids firewall rules on agent stop or uninstall."""
        return self.delete_all_ogk_rules()
