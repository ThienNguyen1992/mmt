"""Tests for Windows Firewall rule manager (idempotency, rollback, full cleanup) (OGK-102)."""

from agent.core.firewall.rule_manager import (
    RULE_PREFIX,
    FirewallRuleManager,
    FirewallRuleSpec,
    parse_ogk_rule_names,
)


class _FakeNetsh:
    def __init__(self, fail_on_rule: str | None = None) -> None:
        self.rules: dict[str, list[str]] = {}
        self.fail_on_rule = fail_on_rule
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str]) -> tuple[int, str, str]:
        self.calls.append(args)
        cmd_str = " ".join(args)
        if args[:4] == ["advfirewall", "firewall", "show", "rule"]:
            target = next((a.split("=", 1)[1] for a in args if a.startswith("name=")), "")
            if target == "all":
                out = "\n".join(f"Rule Name:                            {k}" for k in self.rules)
                return 0, out, ""
            if target in self.rules:
                return 0, f"Rule Name: {target}\n", ""
            return 1, "", "No rules match the specified criteria."

        if args[:4] == ["advfirewall", "firewall", "add", "rule"]:
            name = next(a.split("=", 1)[1] for a in args if a.startswith("name="))
            if self.fail_on_rule and self.fail_on_rule in name:
                return 1, "", "Access denied"
            self.rules[name] = list(args)
            return 0, "Ok.", ""

        if args[:4] == ["advfirewall", "firewall", "delete", "rule"]:
            name = next(a.split("=", 1)[1] for a in args if a.startswith("name="))
            if name in self.rules:
                del self.rules[name]
                return 0, "Deleted 1 rule(s).", ""
            return 1, "", "No rules match."

        return 1, "", f"Unknown netsh command: {cmd_str}"


def test_add_rule_is_idempotent_and_uses_prefix():
    netsh = _FakeNetsh()
    mgr = FirewallRuleManager(runner=netsh)
    spec = FirewallRuleSpec(
        name="AllowServer8443",
        direction="out",
        action="allow",
        protocol="TCP",
        remote_port="8443",
        remote_ip="127.0.0.1",
    )

    assert mgr.add_rule(spec) is True
    assert mgr.add_rule(spec) is True
    assert list(netsh.rules.keys()) == [f"{RULE_PREFIX}AllowServer8443"]


def test_apply_rolls_back_all_batch_rules_on_failure():
    netsh = _FakeNetsh(fail_on_rule="RuleTwo")
    mgr = FirewallRuleManager(runner=netsh)

    specs = [
        FirewallRuleSpec(name="RuleOne", protocol="UDP", remote_port="53"),
        FirewallRuleSpec(name="RuleTwo", protocol="TCP", remote_port="53"),
    ]
    assert mgr.apply(specs) is False
    assert netsh.rules == {}


def test_delete_all_ogk_rules_cleans_ipv4_and_ipv6_rules():
    netsh = _FakeNetsh()
    netsh.rules["WindowsUpdate_KeepMe"] = []
    mgr = FirewallRuleManager(runner=netsh)

    specs = [
        FirewallRuleSpec(
            name="BlockDNS_UDP53_V4",
            protocol="UDP",
            remote_port="53",
            remote_ip="0.0.0.0/0",
        ),
        FirewallRuleSpec(
            name="BlockDNS_UDP53_V6",
            protocol="UDP",
            remote_port="53",
            remote_ip="::/0",
        ),
    ]
    assert mgr.apply(specs) is True
    assert len(netsh.rules) == 3

    removed = mgr.teardown()
    assert removed == 2
    assert list(netsh.rules.keys()) == ["WindowsUpdate_KeepMe"]


def test_parse_ogk_rule_names_supports_english_and_vietnamese():
    out = """
Rule Name:                            OpenGuardKids_RuleA
Tên quy tắc:                          OpenGuardKids_RuleB
Rule Name:                            Core Networking - DNS
"""
    assert parse_ogk_rule_names(out) == [
        "OpenGuardKids_RuleA",
        "OpenGuardKids_RuleB",
    ]
