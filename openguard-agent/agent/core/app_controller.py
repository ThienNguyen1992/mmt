"""Bộ điều khiển ứng dụng: quét tiến trình, bảo vệ hệ thống, băm SHA-256 và thực thi chặn."""

from __future__ import annotations

import ctypes
import hashlib
import os
import sys
import threading
from collections import OrderedDict
from dataclasses import dataclass
from typing import Optional

import psutil

from agent.core.app_name_registry import record_app_name
from agent.core.config import load_config
from agent.core.event_queue import enqueue_event
from agent.core.foreground_app import AppSessionTracker
from agent.core.logger import get_logger
from agent.core.notifier import push_notification
from agent.core.safety_allowlist import is_always_allowed_app
from agent.shared_utils.app_names import resolve_app_display_name

logger = get_logger("app_controller")

# Tiến trình hệ thống Windows và chính OpenGuard Kids — TUYỆT ĐỐI KHÔNG BAO GIỜ KILL
CRITICAL_SYSTEM_PROCESSES = frozenset(
    {
        "system",
        "system idle process",
        "registry",
        "smss.exe",
        "csrss.exe",
        "wininit.exe",
        "services.exe",
        "lsass.exe",
        "lsm.exe",
        "svchost.exe",
        "winlogon.exe",
        "fontdrvhost.exe",
        "dwm.exe",
        "explorer.exe",
        "sihost.exe",
        "taskhostw.exe",
        "runtimebroker.exe",
        "conhost.exe",
        "ctfmon.exe",
        "audiodg.exe",
        "spoolsv.exe",
        "searchindexer.exe",
        "openguardkidsagent.exe",
        "ogkagent.exe",
        "ogkagenttray.exe",
        # Thành phần nền của giao diện Windows / bảo mật / máy ảo: đóng sẽ làm hỏng màn hình,
        # mất kết nối phiên Hyper-V/RDP hoặc treo cả máy.
        "searchhost.exe",
        "shellexperiencehost.exe",
        "startmenuexperiencehost.exe",
        "textinputhost.exe",
        "applicationframehost.exe",
        "dllhost.exe",
        "wmiprvse.exe",
        "backgroundtaskhost.exe",
        "userinit.exe",
        "lsaiso.exe",
        "sgrmbroker.exe",
        "wudfhost.exe",
        "dashost.exe",
        "unsecapp.exe",
        "msdtc.exe",
        "sppsvc.exe",
        "msmpeng.exe",
        "nissrv.exe",
        "securityhealthservice.exe",
        "securityhealthsystray.exe",
        "smartscreen.exe",
        "trustedinstaller.exe",
        "tiworker.exe",
        "mousocoreworker.exe",
        "rdpclip.exe",
        "rdpinput.exe",
        "vmtoolsd.exe",
        "vmcompute.exe",
        "vmms.exe",
        "vmwp.exe",
        "vmmem",
        "memory compression",
        "secure system",
    }
)

# Tài khoản hệ thống: tiến trình chạy dưới các tài khoản này không phải ứng dụng của trẻ
SYSTEM_ACCOUNT_PREFIXES = (
    "nt authority\\",
    "nt service\\",
    "window manager\\",
    "font driver host\\",
    "umfd-",
)


@dataclass
class RunningApp:
    """Thông tin tóm tắt của một tiến trình đang chạy trên hệ điều hành."""

    pid: int
    name: str
    exe_path: Optional[str]


def is_protected_process(app: RunningApp) -> bool:
    """Trả về True nếu tiến trình thuộc nhân hệ thống Windows hoặc chính OpenGuard Kids.

    Ví dụ Input: app=RunningApp(pid=4, name="System", exe_path=None)
    Ví dụ Output: True
    """
    if app.pid in (0, 4) or app.pid == os.getpid():
        return True
    return (app.name or "").strip().lower() in CRITICAL_SYSTEM_PROCESSES


def _process_session_id(pid: int) -> int | None:
    """Số phiên Windows của tiến trình (0 = Session 0 chạy dịch vụ), None nếu không đọc được."""
    if sys.platform != "win32":
        return None
    try:
        session = ctypes.c_ulong(0)
        if ctypes.windll.kernel32.ProcessIdToSessionId(int(pid), ctypes.byref(session)):
            return int(session.value)
    except Exception:
        pass
    return None


def visible_window_pids() -> set[int]:
    """PID của các tiến trình đang có cửa sổ hiển thị có tiêu đề (ứng dụng trẻ đang nhìn thấy).

    Ví dụ Output: {1234, 5678} (notepad++.exe, chrome.exe...)
    """
    pids: set[int] = set()
    if sys.platform != "win32":
        return pids
    try:
        import win32gui
        import win32process

        def _collect(hwnd: int, _extra: object) -> bool:
            if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd).strip():
                pids.add(int(win32process.GetWindowThreadProcessId(hwnd)[1]))
            return True

        win32gui.EnumWindows(_collect, None)
    except Exception as exc:
        logger.debug("Không liệt kê được cửa sổ: %s", exc)
    return pids


def is_safe_to_terminate(
    app: RunningApp, implicit: bool, window_pids: set[int] | None = None
) -> bool:
    """Chốt chặn cuối trước khi đóng tiến trình, để việc chặn không làm hỏng Windows/VM.

    Luôn từ chối: tiến trình của tài khoản hệ thống, dịch vụ ở Session 0, hoặc không đọc được chủ
    sở hữu. Khi ``implicit`` (đóng do hết hạn mức nhóm hoặc chế độ whitelist chứ KHÔNG phải do phụ
    huynh liệt kê đích danh ứng dụng) còn yêu cầu thêm: có cửa sổ đang hiển thị và không nằm
    trong thư mục Windows.

    Ví dụ Input: app=RunningApp(pid=7, name="searchhost.exe", ...), implicit=True
    Ví dụ Output: False
    """
    try:
        proc = psutil.Process(app.pid)
        if (proc.name() or "").lower() != (app.name or "").lower():
            return True  # PID không còn là tiến trình đã quét, việc đóng sẽ là no-op
        user = (proc.username() or "").strip().lower()
    except psutil.NoSuchProcess:
        return True
    except (psutil.AccessDenied, psutil.Error):
        return False
    if not user or user.startswith(SYSTEM_ACCOUNT_PREFIXES):
        return False
    if _process_session_id(app.pid) == 0:
        return False
    if implicit:
        exe = (app.exe_path or "").strip().lower()
        windir = os.environ.get("SystemRoot", "C:\\Windows").strip().lower().rstrip("\\")
        if exe.startswith(windir + "\\"):
            return False
        if window_pids is not None and app.pid not in window_pids:
            return False
    return True


def scan_running_processes() -> list[RunningApp]:
    """Liệt kê an toàn các tiến trình đang chạy, bỏ qua lỗi AccessDenied/NoSuchProcess.

    Ví dụ Output: [RunningApp(pid=1234, name="chrome.exe", exe_path="C:/.../chrome.exe")]
    """
    apps: list[RunningApp] = []
    for proc in psutil.process_iter(["pid", "name", "exe"]):
        try:
            info = proc.info
            apps.append(
                RunningApp(
                    pid=int(info["pid"]),
                    name=info.get("name") or "",
                    exe_path=info.get("exe"),
                )
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return apps


_MAX_HASH_CACHE_SIZE = 1024
_hash_cache: OrderedDict[str, tuple[int, int, str]] = OrderedDict()
_hash_lock = threading.Lock()


def clear_hash_cache() -> None:
    """Xóa sạch bộ nhớ đệm lưu mã băm SHA-256 của các tệp thực thi."""
    with _hash_lock:
        _hash_cache.clear()


def compute_file_hash(path: Optional[str]) -> Optional[str]:
    """Tính mã băm SHA-256 của tệp tại `path`, dùng cache LRU theo cặp (st_mtime_ns, st_size).

    Ví dụ Input: path="C:/Windows/System32/notepad.exe"
    Ví dụ Output: "e3b0c44298fc1c149afbf4c8996fb924..." (hoặc None nếu không đọc được)
    """
    if not path:
        return None
    try:
        st = os.stat(path)
    except OSError:
        return None

    with _hash_lock:
        cached = _hash_cache.get(path)
        if cached and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
            _hash_cache.move_to_end(path)
            return cached[2]

    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
    except OSError:
        return None

    digest = h.hexdigest().lower()
    with _hash_lock:
        _hash_cache[path] = (st.st_mtime_ns, st.st_size, digest)
        _hash_cache.move_to_end(path)
        while len(_hash_cache) > _MAX_HASH_CACHE_SIZE:
            _hash_cache.popitem(last=False)
    return digest


def _match_app_rule(app: RunningApp, rules: list) -> tuple[dict, str] | None:
    """Tìm luật ứng dụng khớp nhất với `app` theo thứ tự ưu tiên hash > path > name."""
    if not rules:
        return None
    name_lower = (app.name or "").strip().lower()
    path_lower = (app.exe_path or "").strip().lower()
    has_hash_rule = any(r.get("match_type") == "hash" for r in rules)
    file_hash = compute_file_hash(app.exe_path) if has_hash_rule else None

    for match_type in ("hash", "path", "name"):
        for rule in rules:
            if rule.get("match_type") != match_type:
                continue
            value = str(rule.get("value", "")).strip().lower()
            if not value:
                continue
            matched = (
                (match_type == "hash" and file_hash is not None and file_hash == value)
                or (match_type == "path" and path_lower == value)
                or (match_type == "name" and name_lower == value)
            )
            if matched:
                return rule, match_type
    return None


def evaluate_app(app: RunningApp, app_rules: dict) -> tuple[str, Optional[str], str]:
    """Đánh giá ứng dụng theo luật policy với thứ tự ưu tiên ``hash > path > name``.

    Ví dụ Input: app=RunningApp(pid=200, name="steam.exe", exe_path=None),
        app_rules={"mode": "blacklist", "rules": [{"match_type": "name",
        "value": "steam.exe", "action": "block", "group": "gaming"}]}
    Ví dụ Output: ("block", "gaming", "rule_name_block")
    """
    if is_protected_process(app):
        return "allow", "other", "system_protected"

    # Miễn chặn vĩnh viễn: gọi điện khẩn cấp, màn hình khóa/đăng nhập, trợ năng.
    # Trả group None để không bị trừ ngân sách nhóm hay bị khóa theo hạn mức.
    if is_always_allowed_app(app.name):
        return "allow", None, "safety_allowlist"

    mode = str(app_rules.get("mode", "blacklist")).lower()
    rules = app_rules.get("rules") or []
    default_action = "block" if mode == "whitelist" else "allow"

    hit = _match_app_rule(app, rules)
    if hit is not None:
        rule, match_type = hit
        action = str(rule.get("action", "allow")).lower()
        return action, str(rule.get("group") or "other"), f"rule_{match_type}_{action}"

    reason = "whitelist_not_listed" if default_action == "block" else "default_allow"
    return default_action, "other", reason


def find_matched_app_rule_reason(app: RunningApp, app_rules: dict) -> Optional[str]:
    """Tìm lý do tùy chỉnh (field ``reason``) phụ huynh nhập cho luật ứng dụng khớp với ``app``.

    Ví dụ Input: app=RunningApp(pid=200, name="steam.exe", exe_path=None),
        app_rules={"rules": [{"match_type": "name", "value": "steam.exe",
                              "action": "block", "reason": "Tập trung ôn thi"}]}
    Ví dụ Output: "Tập trung ôn thi"
    """
    if is_protected_process(app):
        return None
    hit = _match_app_rule(app, app_rules.get("rules") or [])
    if hit is None:
        return None
    text = str(hit[0].get("reason") or "").strip()
    return text or None


def terminate_process(pid: int, grace_timeout: float = 2.0) -> bool:
    """Yêu cầu kết thúc tiến trình `pid` nhẹ nhàng, chuyển sang force-kill nếu quá thời gian chờ.

    Ví dụ Input: pid=4567, grace_timeout=2.0
    Ví dụ Output: True (đã dừng hoặc không còn tồn tại) hoặc False (bị từ chối quyền)
    """
    if pid in (0, 4) or pid == os.getpid():
        logger.error("Từ chối kill tiến trình được bảo vệ PID=%s", pid)
        return False
    try:
        p = psutil.Process(pid)
        p.terminate()
        try:
            p.wait(timeout=grace_timeout)
        except psutil.TimeoutExpired:
            p.kill()
            p.wait(timeout=grace_timeout)
        return True
    except psutil.NoSuchProcess:
        return True
    except psutil.AccessDenied as exc:
        logger.warning("Không đủ quyền terminate PID %s: %s", pid, exc)
        return False


class AppController:
    """Thực thi luật chặn ứng dụng và giới hạn ngân sách theo nhóm từ policy hiện hành."""

    def __init__(
        self,
        enforcer,
        screen_time_counter=None,
        on_block_event=None,
    ) -> None:
        """Khởi tạo AppController gắn với bộ thực thi policy và bộ đếm thời gian màn hình.

        Ví dụ Input: enforcer=runtime, screen_time_counter=screen_time
        Ví dụ Output: None
        """
        self.enforcer = enforcer
        self.screen_time_counter = screen_time_counter
        self.on_block_event = on_block_event
        self._already_notified: set[int] = set()

    # Chốt chặn an toàn và nguồn cửa sổ có thể thay thế khi kiểm thử
    _safe_to_terminate = staticmethod(is_safe_to_terminate)
    _visible_window_pids = staticmethod(visible_window_pids)

    def _get_policy_content_and_id(self) -> tuple[dict, str | None]:
        """Trích xuất nội dung policy hiệu lực và mã policy_id từ enforcer hoặc runtime.

        Ví dụ Output: ({"app_rules": {"mode": "blacklist", "rules": []}}, "12")
        """
        get_eff_fn = getattr(self.enforcer, "get_effective_policy", None)
        if callable(get_eff_fn):
            raw = get_eff_fn() or {}
        else:
            raw = self.enforcer.get_content() or {}
        if isinstance(raw.get("policy"), dict):
            content = raw["policy"]
        else:
            content = raw
        policy_id = None
        enforcer_obj = getattr(self.enforcer, "enforcer", self.enforcer)
        get_pid_fn = getattr(enforcer_obj, "get_current_policy_id", None)
        if callable(get_pid_fn):
            pid_val = get_pid_fn()
            policy_id = str(pid_val) if pid_val else None
        elif content.get("policy_id"):
            policy_id = str(content["policy_id"])
        return content, policy_id

    def enforce_once(self) -> list[RunningApp]:
        """Quét tiến trình một lượt, đóng ứng dụng vi phạm và phát thông báo + sự kiện NT4.

        Ví dụ Output: [RunningApp(pid=4567, name="steam.exe", exe_path="C:/.../steam.exe")]
        """
        content, policy_id = self._get_policy_content_and_id()
        app_rules = content.get("app_rules") or {
            "mode": "blacklist",
            "rules": [],
            "group_quotas_min": {},
        }

        running_apps = scan_running_processes()
        alive_pids: set[int] = set()
        blocked: list[RunningApp] = []
        cfg: dict | None = None
        window_pids: set[int] | None = None

        for app in running_apps:
            alive_pids.add(app.pid)
            action, group, reason = evaluate_app(app, app_rules)
            # "Ngầm" = không phải phụ huynh liệt kê đích danh ứng dụng này
            implicit = action == "block" and reason == "whitelist_not_listed"

            # Giới hạn phút riêng của ứng dụng (Blacklist: "notepad.exe · 10 phút")
            if action == "allow" and reason == "rule_name_allow":
                if self._app_limit_exhausted(app, app_rules):
                    action = "block"
                    reason = f"app_limit_exhausted:{(app.name or '').lower()}"

            if action == "allow" and group and self.screen_time_counter is not None:
                rem = self.screen_time_counter.get_group_remaining_sec(group)
                if rem is not None and rem <= 0:
                    implicit = not reason.startswith("rule_")
                    action = "block"
                    reason = f"group_quota_exhausted:{group}"

            if action == "block":
                if implicit and window_pids is None:
                    window_pids = self._visible_window_pids()
                if not self._safe_to_terminate(app, implicit, window_pids):
                    continue
                custom_reason = (
                    None
                    if reason.startswith(("group_quota_exhausted", "app_limit_exhausted"))
                    else find_matched_app_rule_reason(app, app_rules)
                )
                if terminate_process(app.pid):
                    blocked.append(app)
                    if app.pid not in self._already_notified:
                        self._already_notified.add(app.pid)
                        self._notify_child(app, reason, custom_reason=custom_reason)
                        if cfg is None:
                            cfg = load_config()
                        enqueue_event(
                            event_type="blocked_app",
                            subject=app.name,
                            policy_id=policy_id,
                            device_id=cfg.get("device_id") or None,
                            child_id=cfg.get("child_id") or None,
                        )
                        if self.on_block_event:
                            self.on_block_event(app, group, reason)

        self._cleanup_notified_cache(alive_pids)
        return blocked

    def _app_limit_exhausted(self, app: RunningApp, app_rules: dict) -> bool:
        """True nếu ứng dụng khớp luật Allow có ``daily_limit_min`` và đã dùng hết số phút đó."""
        get_used = getattr(self.screen_time_counter, "get_app_used_sec", None)
        if not callable(get_used):
            return False
        hit = _match_app_rule(app, app_rules.get("rules") or [])
        if hit is None:
            return False
        try:
            limit_min = int(hit[0].get("daily_limit_min") or 0)
        except (TypeError, ValueError):
            return False
        if limit_min <= 0:
            return False
        return int(get_used(app.name)) >= limit_min * 60

    @staticmethod
    def _notify_child(
        app: RunningApp, reason: str, custom_reason: Optional[str] = None
    ) -> None:
        """Đẩy thông báo minh bạch (NT4) cho trẻ biết ứng dụng vừa bị đóng và lý do.

        Ví dụ Input: app=RunningApp(pid=4567, name="steam.exe", exe_path=None),
            reason="rule_name_block", custom_reason="Ôn thi cuối kỳ"
        Ví dụ Output: None
        """
        cleaned_custom = (custom_reason or "").strip() or None
        if cleaned_custom:
            human_reason = cleaned_custom
        elif reason.startswith("app_limit_exhausted"):
            human_reason = "Daily time limit for this app has been used up."
        elif reason.startswith("group_quota_exhausted"):
            human_reason = "Daily time budget for this app group has been used up."
        else:
            human_reason = "Application is restricted by Parent policy."
        display_name = resolve_app_display_name(app.name, app.exe_path)
        push_notification(
            "blocked_app",
            {
                "app_name": app.name,
                "display_name": display_name,
                "reason": human_reason,
                "custom_reason": cleaned_custom,
                "reason_code": reason,
                "rule_owner": "Parent",
                "message": (
                    f"Application '{display_name}' was closed.\n"
                    f"Reason: {human_reason}\n"
                    "Rule set by Parent."
                ),
            },
        )

    def _cleanup_notified_cache(self, alive_pids: set[int] | None = None) -> None:
        """Dọn khỏi tập `_already_notified` các PID đã thoát để tránh rò rỉ bộ nhớ."""
        if not self._already_notified:
            return
        try:
            alive = alive_pids if alive_pids is not None else {p.pid for p in psutil.process_iter(["pid"])}
            self._already_notified &= alive
        except Exception:
            pass


class AppControllerWorker:
    """Worker nền chạy mỗi 3 giây để chặn ứng dụng vi phạm và ghi phiên dùng foreground."""

    def __init__(self, runtime, interval_sec: float = 3.0) -> None:
        """Khởi tạo worker nền quản lý AppController và AppSessionTracker.

        Ví dụ Input: runtime=agent_runtime, interval_sec=3.0
        Ví dụ Output: None
        """
        self.runtime = runtime
        self.interval_sec = float(interval_sec)
        self.controller = AppController(
            enforcer=runtime,
            screen_time_counter=getattr(runtime, "screen_time", None),
        )
        self.session_tracker = AppSessionTracker(
            device_id=getattr(runtime, "device_id", None),
            child_id=getattr(runtime, "child_id", "unknown"),
            enforcer=getattr(runtime, "enforcer", runtime),
            name_recorder=record_app_name,
        )
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def step(self) -> None:
        """Thực hiện một chu kỳ kiểm tra luật ứng dụng và cập nhật phiên foreground hiện tại."""
        self.controller.screen_time_counter = getattr(self.runtime, "screen_time", None)
        self.controller.enforce_once()
        if getattr(self.runtime, "is_locked", lambda: False)():
            self.session_tracker.flush()
        else:
            self.session_tracker.update_from_foreground(
                getattr(self.runtime, "_user_fg_process", None)
            )

    def start(self) -> None:
        """Khởi chạy luồng nền thực thi kiểm soát ứng dụng nếu chưa chạy."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop, name="app-controller-worker", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        """Dừng luồng nền kiểm soát ứng dụng và ghi chốt phiên foreground còn lại."""
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self.session_tracker.flush()

    def _run_loop(self) -> None:
        """Vòng lặp nền gọi `step()` định kỳ theo `interval_sec` cho tới khi dừng."""
        while not self._stop_event.wait(self.interval_sec):
            try:
                self.step()
            except Exception as exc:
                logger.warning("AppControllerWorker step lỗi: %s", exc)
