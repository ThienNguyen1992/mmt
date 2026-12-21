"""Nút "Kiểm tra SafeSearch" trên Tray: ĐẠT/KHÔNG ĐẠT cho Google, YouTube, Bing, DuckDuckGo."""

from __future__ import annotations

from agent.core.dns_proxy.safesearch import SAFESEARCH_TARGETS
from agent.core.ipc_server import handle_safesearch_check_request
from agent.core.safesearch_check import SAFESEARCH_CHECKS, run_safesearch_check
from agent.tray.popup_ui import format_safesearch_summary
from agent.tray.tray_app import get_tray_menu_labels


def _good(host: str) -> list[str]:
    return list(SAFESEARCH_TARGETS[host][1])


def test_every_checked_host_is_in_the_safesearch_table() -> None:
    assert len(SAFESEARCH_CHECKS) == 4
    assert all(host in SAFESEARCH_TARGETS for _label, host in SAFESEARCH_CHECKS)


def test_all_pass_when_dns_returns_safesearch_ips() -> None:
    result = run_safesearch_check(resolver=_good)
    assert result["status"] == "pass"
    assert all(r["ok"] for r in result["rows"])
    headline, color, rows = format_safesearch_summary(result)
    assert "cả 4 dịch vụ" in headline and color == "green"
    assert all(ok and detail == "Đã bật" for _label, ok, detail in rows)


def test_fail_when_one_service_returns_normal_ip() -> None:
    def resolver(host: str) -> list[str]:
        return ["142.250.4.100"] if host == "www.youtube.com" else _good(host)

    result = run_safesearch_check(resolver=resolver)
    assert result["status"] == "fail"
    failed = [r["label"] for r in result["rows"] if not r["ok"]]
    assert failed == ["YouTube"]
    headline, color, rows = format_safesearch_summary(result)
    assert color == "amber" and "chưa bật" in headline
    assert ("YouTube", False, "Chưa bật") in rows


def test_dns_error_is_reported_not_raised() -> None:
    def resolver(host: str) -> list[str]:
        raise OSError("no dns")

    result = run_safesearch_check(resolver=resolver)
    assert result["status"] == "fail"
    _headline, _color, rows = format_safesearch_summary(result)
    assert all(detail.startswith("Không tra được") for _l, _ok, detail in rows)


def test_parent_turned_safesearch_off_is_not_a_failure() -> None:
    result = run_safesearch_check(enforced=False, resolver=lambda h: ["142.250.4.100"])
    assert result["status"] == "disabled"
    headline, color, rows = format_safesearch_summary(result)
    assert "tắt" in headline and color == "amber"
    assert all(detail == "Bố mẹ đang tắt" for _l, _ok, detail in rows)


def test_ipc_handler_reads_policy_flag(monkeypatch) -> None:
    import agent.core.safesearch_check as ssc

    monkeypatch.setattr(ssc, "_system_resolve_ipv4", lambda h: ["142.250.4.100"])
    monkeypatch.setattr(
        ssc, "run_safesearch_check", lambda enforced=True, resolver=None: {"enforced": enforced}
    )

    class _Rt:
        def __init__(self, flag):
            self.flag = flag

        def get_effective_policy(self):
            return {"domain_rules": {"safesearch_enforce": self.flag}}

    assert handle_safesearch_check_request(_Rt(False)) == {"enforced": False}
    assert handle_safesearch_check_request(_Rt(True)) == {"enforced": True}
    assert handle_safesearch_check_request(object()) == {"enforced": True}  # không có policy


def test_tray_menu_has_safesearch_check_and_still_no_quit() -> None:
    labels = get_tray_menu_labels()
    assert "Kiểm tra SafeSearch" in labels
    assert all(f.lower() not in lbl.lower() for lbl in labels for f in ("thoát", "quit", "exit"))
