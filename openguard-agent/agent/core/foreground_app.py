"""Kiểm tra ứng dụng đang chạy ở cửa sổ tiền cảnh (foreground) và ánh xạ sang nhóm ứng dụng."""

from __future__ import annotations

import os
import sys
import time
from typing import Any, Callable

# Tiến trình "khung" chứa cửa sổ của app Store/UWP (Solitaire, Calculator, Xbox...).
# GetForegroundWindow trả về khung này thay vì app thật bên trong.
UWP_FRAME_HOSTS = frozenset({"applicationframehost.exe"})


def resolve_uwp_child_pid(
    hwnd: int,
    host_pid: int,
    enum_children: Callable[[int], list[int]],
    get_pid: Callable[[int], int],
) -> int | None:
    """Tìm PID của app UWP thật nằm trong khung ApplicationFrameHost.

    Cửa sổ con (CoreWindow) thuộc tiến trình app thật nên có PID khác PID của khung.

    Ví dụ Input: hwnd=0x1234, host_pid=900 (khung), con có PID 4321 (Solitaire.exe)
    Ví dụ Output: 4321 (hoặc None nếu app đang bị treo/thu nhỏ, không có cửa sổ con)
    """
    try:
        children = enum_children(hwnd)
    except Exception:
        return None
    for child in children:
        try:
            pid = int(get_pid(child))
        except Exception:
            continue
        if pid > 0 and pid != host_pid:
            return pid
    return None


def match_core_window_by_title(
    title: str, host_pid: int, core_windows: list[tuple[str, int]]
) -> int | None:
    """Dự phòng: tìm CoreWindow cấp ngoài cùng cùng tiêu đề với khung UWP.

    Khi app UWP bị tạm dừng/tách khỏi khung, CoreWindow không còn là cửa sổ con nhưng
    vẫn giữ nguyên tiêu đề.

    Ví dụ Input: title="Solitaire", host_pid=900,
        core_windows=[("Solitaire", 4321), ("Window", 77)]
    Ví dụ Output: 4321
    """
    if not title:
        return None
    for win_title, pid in core_windows:
        if win_title == title and pid > 0 and pid != host_pid:
            return pid
    return None


def get_foreground_process_name() -> str | None:
    """Trả về tên tệp thực thi viết thường của cửa sổ foreground hiện tại trên Windows.

    Với app Store/UWP, trả về tên app thật (vd "solitaire.exe") thay vì
    "applicationframehost.exe".

    Ví dụ Output: "chrome.exe" (hoặc None nếu không ở phiên Windows tương tác)
    """
    if sys.platform != "win32":
        return None
    try:
        import psutil
        import win32gui
        import win32process

        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            return None
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        if not pid or pid <= 0:
            return None
        name = psutil.Process(pid).name().lower()
        if name in UWP_FRAME_HOSTS:

            def _enum_children(parent: int) -> list[int]:
                found: list[int] = []
                win32gui.EnumChildWindows(parent, lambda h, acc: acc.append(h) or True, found)
                return found

            child_pid = resolve_uwp_child_pid(
                hwnd,
                pid,
                _enum_children,
                lambda h: win32process.GetWindowThreadProcessId(h)[1],
            )
            if not child_pid:

                def _core_windows() -> list[tuple[str, int]]:
                    found: list[tuple[str, int]] = []

                    def _cb(h: int, acc: list[tuple[str, int]]) -> bool:
                        if win32gui.GetClassName(h) == "Windows.UI.Core.CoreWindow":
                            acc.append(
                                (
                                    win32gui.GetWindowText(h),
                                    win32process.GetWindowThreadProcessId(h)[1],
                                )
                            )
                        return True

                    win32gui.EnumWindows(_cb, found)
                    return found

                try:
                    child_pid = match_core_window_by_title(
                        win32gui.GetWindowText(hwnd), pid, _core_windows()
                    )
                except Exception:
                    child_pid = None
            if child_pid:
                try:
                    name = psutil.Process(child_pid).name().lower()
                except Exception:
                    pass
        return name
    except Exception:
        return None


def _extract_content(policy_or_enforcer: dict[str, Any] | Any) -> dict[str, Any]:
    """Trích xuất dictionary nội dung policy từ dict thô hoặc đối tượng PolicyEnforcer.

    Ví dụ Input: policy_or_enforcer={"policy": {"app_rules": {"rules": []}}}
    Ví dụ Output: {"app_rules": {"rules": []}}
    """
    if isinstance(policy_or_enforcer, dict):
        if isinstance(policy_or_enforcer.get("policy"), dict):
            return policy_or_enforcer["policy"]
        return policy_or_enforcer
    get_content_fn = getattr(policy_or_enforcer, "get_content", None)
    if callable(get_content_fn):
        return get_content_fn() or {}
    return {}


def get_foreground_app_group(
    policy_or_enforcer: dict[str, Any] | Any,
    override_process_name: str | None = None,
) -> tuple[str | None, str | None]:
    """Trả về cặp `(process_name, group)` cho ứng dụng đang mở ở cửa sổ tiền cảnh.

    Ví dụ Input: policy_or_enforcer={"app_rules": {"rules": [{"match_type": "name",
        "value": "roblox.exe", "group": "gaming"}]}}, override_process_name="roblox.exe"
    Ví dụ Output: ("roblox.exe", "gaming")
    """
    proc_name = override_process_name or get_foreground_process_name()
    if not proc_name:
        return None, None

    proc_lower = proc_name.strip().lower()
    proc_base = os.path.basename(proc_lower)
    proc_stem = proc_base[:-4] if proc_base.endswith(".exe") else proc_base

    content = _extract_content(policy_or_enforcer)
    app_rules = content.get("app_rules") or {}
    rules = app_rules.get("rules") or []

    for rule in rules:
        if not isinstance(rule, dict):
            continue
        match_type = str(rule.get("match_type", "name")).lower()
        val = str(rule.get("value", "")).strip().lower()
        if not val:
            continue
        val_stem = val[:-4] if val.endswith(".exe") else val

        matched = False
        if match_type == "name":
            matched = proc_base == val or proc_stem == val_stem
        elif match_type == "path":
            matched = val in proc_lower
        elif match_type == "hash":
            matched = proc_lower == val

        if matched:
            return proc_base, str(rule.get("group") or "other")

    return proc_base, "other"


def app_limit_key(value: str | None) -> str:
    """Khóa đếm phút riêng của một ứng dụng: tên tiến trình chữ thường, bỏ đuôi ``.exe``.

    Ví dụ Input: value="C:/Apps/Notepad++.EXE"
    Ví dụ Output: "notepad++"
    """
    base = os.path.basename(str(value or "").strip().lower())
    return base[:-4] if base.endswith(".exe") else base


def find_app_limit(content: dict[str, Any], process_name: str | None) -> tuple[str, int] | None:
    """Tìm luật Allow theo tên có ``daily_limit_min`` khớp với tiến trình ``process_name``.

    Ví dụ Input: content={"app_rules": {"rules": [{"match_type": "name", "value": "notepad.exe",
        "action": "allow", "daily_limit_min": 10}]}}, process_name="notepad.exe"
    Ví dụ Output: ("notepad", 10)
    """
    key = app_limit_key(process_name)
    if not key:
        return None
    for rule in (content.get("app_rules") or {}).get("rules") or []:
        if not isinstance(rule, dict):
            continue
        if str(rule.get("match_type", "name")).lower() != "name":
            continue
        if str(rule.get("action", "allow")).lower() != "allow":
            continue
        try:
            limit = int(rule.get("daily_limit_min") or 0)
        except (TypeError, ValueError):
            continue
        if limit > 0 and app_limit_key(rule.get("value")) == key:
            return key, limit
    return None


class AppSessionTracker:
    """Phát cặp sự kiện ``app_start`` và ``app_stop`` kèm thời lượng sử dụng tiền cảnh chính xác."""

    def __init__(
        self,
        device_id: str | None,
        child_id: str | None,
        enforcer: Any,
        enqueue_fn: Callable[..., Any] | None = None,
        mono_fn: Callable[[], float] | None = None,
        name_recorder: Callable[[str], Any] | None = None,
    ) -> None:
        """Khởi tạo bộ theo dõi phiên sử dụng ứng dụng foreground theo đồng hồ monotonic.

        `name_recorder` (tùy chọn) được gọi một lần khi app mới lên foreground để ghi nhận tên thật.

        Ví dụ Input: device_id="dev-1", child_id="child-1", enforcer=enforcer_obj
        Ví dụ Output: None
        """
        self.device_id = device_id
        self.child_id = child_id
        self.enforcer = enforcer
        if enqueue_fn is None:
            from agent.core.event_queue import enqueue_event

            self.enqueue_fn = enqueue_event
        else:
            self.enqueue_fn = enqueue_fn
        self._mono_fn = mono_fn or time.monotonic
        self._name_recorder = name_recorder
        self._current_app: str | None = None
        self._started_mono: float = 0.0

    def _policy_id(self) -> str | None:
        """Lấy `policy_id` hiện tại từ đối tượng enforcer nếu có hỗ trợ.

        Ví dụ Output: "12" (hoặc None)
        """
        fn = getattr(self.enforcer, "get_current_policy_id", None)
        if callable(fn):
            val = fn()
            return str(val) if val else None
        return None

    def update(self, current_process: str | None) -> None:
        """Cập nhật tiến trình tiền cảnh mới; chốt `app_stop` cho app cũ và mở `app_start` mới.

        Ví dụ Input: current_process="chrome.exe"
        Ví dụ Output: None (đưa sự kiện vào hàng đợi nếu chuyển ứng dụng)
        """
        proc = os.path.basename(current_process.strip().lower()) if current_process else None
        if proc == self._current_app:
            return
        now = float(self._mono_fn())
        policy_id = self._policy_id()

        if self._current_app is not None:
            dur = max(1, int(round(now - self._started_mono)))
            self.enqueue_fn(
                event_type="app_stop",
                subject=self._current_app,
                duration_sec=dur,
                policy_id=policy_id,
                device_id=self.device_id,
                child_id=self.child_id,
            )

        self._current_app = proc
        if proc is not None:
            if self._name_recorder is not None:
                try:
                    self._name_recorder(proc)
                except Exception:  # không bao giờ để việc đọc tên làm hỏng việc đếm giờ app
                    pass
            self._started_mono = now
            self.enqueue_fn(
                event_type="app_start",
                subject=proc,
                duration_sec=0,
                policy_id=policy_id,
                device_id=self.device_id,
                child_id=self.child_id,
            )

    def update_from_foreground(self, override_process_name: str | None = None) -> None:
        """Lấy tên ứng dụng foreground (ưu tiên giá trị IPC truyền vào) và gọi `update()`.

        Ví dụ Input: override_process_name="notepad.exe"
        Ví dụ Output: None
        """
        proc = override_process_name or get_foreground_process_name()
        self.update(proc)

    def flush(self) -> None:
        """Kết thúc và ghi nhận sự kiện `app_stop` cho phiên ứng dụng hiện tại (nếu đang mở)."""
        self.update(None)
