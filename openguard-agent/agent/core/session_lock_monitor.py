"""Giám sát trạng thái khóa phiên Windows (Win+L, Screen Saver, chuyển người dùng nhanh)."""

from __future__ import annotations

import ctypes
import sys
import threading

# Mã thông điệp Win32 báo trạng thái phiên làm việc (WTS) thay đổi
WM_WTSSESSION_CHANGE = 0x02B1
# Mã thông điệp Win32 yêu cầu thoát vòng lặp bơm thông điệp (message pump)
WM_QUIT = 0x0012
# Mã sự kiện WTS cho biết người dùng vừa khóa màn hình (Win+L)
WTS_SESSION_LOCK = 0x7
# Mã sự kiện WTS cho biết người dùng vừa mở khóa phiên làm việc
WTS_SESSION_UNLOCK = 0x8
# Cờ đăng ký nhận thông báo WTS cho tất cả các phiên trên máy
NOTIFY_FOR_ALL_SESSIONS = 1


# Cờ quyền đọc đối tượng Desktop khi mở Input Desktop hiện tại qua Win32
DESKTOP_READOBJECTS = 0x0001
# Mã chỉ mục lấy tên đối tượng Desktop trong hàm GetUserObjectInformationW
UOI_NAME = 2


def is_session_zero() -> bool:
    """Kiểm tra tiến trình hiện tại có chạy trong Session 0 (Windows Service) không.

    Trong Session 0 không có Input Desktop của người dùng nên OpenInputDesktop luôn
    thất bại; khi đó không được coi đó là "màn hình đang khóa".

    Ví dụ Output: True (khi chạy dưới dạng service), False (khi chạy trong phiên người dùng)
    """
    if sys.platform != "win32":
        return False
    try:
        kernel32 = ctypes.windll.kernel32
        session_id = ctypes.c_ulong(0)
        pid = kernel32.GetCurrentProcessId()
        if not kernel32.ProcessIdToSessionId(pid, ctypes.byref(session_id)):
            return False
        return int(session_id.value) == 0
    except Exception:
        return False


def is_workstation_locked() -> bool:
    """Kiểm tra trực tiếp qua Win32 Desktop xem màn hình có đang bị khóa (Win+L) không.

    Ví dụ Input: Không có tham số.
    Ví dụ Output: True (khi màn hình Winlogon đang khóa), False (khi đang ở Desktop)
    """
    if sys.platform != "win32":
        return False
    try:
        user32 = ctypes.windll.user32
        hdesk = user32.OpenInputDesktop(0, False, DESKTOP_READOBJECTS)
        if not hdesk:
            return True
        try:
            buf = ctypes.create_unicode_buffer(64)
            needed = ctypes.c_ulong(0)
            ok = user32.GetUserObjectInformationW(
                hdesk, UOI_NAME, buf, ctypes.sizeof(buf), ctypes.byref(needed)
            )
            if ok and buf.value.lower() == "winlogon":
                return True
            return False
        finally:
            user32.CloseDesktop(hdesk)
    except Exception:
        return False


class SessionLockMonitor:
    """Theo dõi trạng thái khóa màn hình qua dữ liệu telemetry IPC hoặc thông báo WTS."""

    def __init__(self, hook_os: bool = True) -> None:
        """Khởi tạo bộ giám sát khóa phiên, bật lắng nghe WTS khi chạy trên Windows.

        Ví dụ Input: hook_os=True
        Ví dụ Output: None
        """
        self._hook_os = hook_os and sys.platform == "win32"
        self._locked = False
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._ready = threading.Event()
        self._stop_event = threading.Event()
        self._lock = threading.Lock()

    def handle_wts_event(self, event_code: int) -> None:
        """Cập nhật trạng thái khóa nội bộ dựa theo mã sự kiện WTS nhận được.

        Ví dụ Input: event_code=WTS_SESSION_LOCK (0x7)
        Ví dụ Output: None (đặt _locked=True)
        """
        with self._lock:
            if event_code == WTS_SESSION_LOCK:
                self._locked = True
            elif event_code == WTS_SESSION_UNLOCK:
                self._locked = False

    def is_locked(self, override_session_locked: bool | None = None) -> bool:
        """Kiểm tra phiên người dùng có đang bị khóa không (ưu tiên giá trị IPC truyền vào).

        Ví dụ Input: override_session_locked=True
        Ví dụ Output: True
        """
        if override_session_locked is not None:
            return bool(override_session_locked)
        with self._lock:
            if self._locked:
                return True
        if (
            self._hook_os
            and self._thread is not None
            and self._thread.is_alive()
            and not is_session_zero()
        ):
            return is_workstation_locked()
        return False

    def start(self) -> None:
        """Khởi chạy luồng nền tạo cửa sổ ẩn và đăng ký nhận thông báo WTS trên Windows."""
        if not self._hook_os:
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._ready.clear()
        self._thread = threading.Thread(target=self._run_loop, name="session-lock-mon", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=1.0)

    def stop(self) -> None:
        """Gửi thông điệp WM_QUIT để dừng vòng lặp bơm tin nhắn Win32 và chờ thoát luồng."""
        self._stop_event.set()
        if self._thread_id is not None and sys.platform == "win32":
            try:
                ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            except Exception:
                pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def _run_loop(self) -> None:
        """Vòng lặp Win32 tạo HWND_MESSAGE ẩn, đăng ký WTS và chạy `PumpMessages()`."""
        hwnd = None
        try:
            import win32api
            import win32con
            import win32gui

            self._thread_id = win32api.GetCurrentThreadId()

            def _wnd_proc(h: int, msg: int, wparam: int, lparam: int) -> int:
                """Hàm xử lý thông điệp cửa sổ Win32 bắt sự kiện `WM_WTSSESSION_CHANGE`.

                Ví dụ Input: h=1024, msg=0x02B1, wparam=0x7, lparam=1
                Ví dụ Output: 0 (kết quả trả về từ DefWindowProc)
                """
                if msg == WM_WTSSESSION_CHANGE:
                    self.handle_wts_event(int(wparam))
                return win32gui.DefWindowProc(h, msg, wparam, lparam)

            wc = win32gui.WNDCLASS()
            wc.lpfnWndProc = _wnd_proc
            wc.hInstance = win32api.GetModuleHandle(None)
            wc.lpszClassName = f"OGKSessionLockMon_{id(self)}"
            try:
                class_atom = win32gui.RegisterClass(wc)
            except Exception:
                class_atom = wc.lpszClassName

            hwnd = win32gui.CreateWindow(
                class_atom,
                "OGKSessionLockMon",
                0,
                0,
                0,
                0,
                0,
                win32con.HWND_MESSAGE,
                0,
                wc.hInstance,
                None,
            )
            ctypes.windll.wtsapi32.WTSRegisterSessionNotification(hwnd, NOTIFY_FOR_ALL_SESSIONS)
            self._ready.set()
            win32gui.PumpMessages()
        except Exception:
            self._ready.set()
        finally:
            if hwnd:
                try:
                    ctypes.windll.wtsapi32.WTSUnRegisterSessionNotification(hwnd)
                    import win32gui

                    win32gui.DestroyWindow(hwnd)
                except Exception:
                    pass
