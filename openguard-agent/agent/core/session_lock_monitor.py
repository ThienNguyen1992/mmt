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


# Hằng số WTSQuerySessionInformation để đọc cờ khóa của một phiên (độc lập với OpenInputDesktop)
WTS_CURRENT_SERVER_HANDLE = 0
WTS_CURRENT_SESSION = 0xFFFFFFFF
WTS_SESSION_INFO_EX = 25
# Trạng thái kết nối phiên: 0 = đang hoạt động, 4 = đã ngắt kết nối (đóng cửa sổ Hyper-V/RDP)
WTS_ACTIVE = 0
WTS_DISCONNECTED = 4
# Cờ khóa trong WTSINFOEX_LEVEL1: 0 = đang khóa, 1 = đã mở khóa (Windows 8 trở lên)
WTS_SESSIONSTATE_LOCK = 0
WTS_SESSIONSTATE_UNLOCK = 1


# Đọc (trạng thái kết nối, cờ khóa) của một phiên qua WTSSessionInfoEx:
# 1. Gọi WTSQuerySessionInformationW; thất bại thì trả về None (không đoán).
# 2. Đọc SessionState/SessionFlags tại offset 12/16 của WTSINFOEXW (union căn lề 8 byte).
def query_wts_session(session_id: int = WTS_CURRENT_SESSION) -> tuple[int, int] | None:
    """Trả về ``(session_state, session_flags)`` của phiên, hoặc None nếu không đọc được.

    Ví dụ Output: (0, 1) = phiên đang hoạt động và đã mở khóa; (0, 0) = đang ở màn hình khóa.
    """
    if sys.platform != "win32":
        return None
    try:
        from ctypes import wintypes

        wtsapi = ctypes.windll.wtsapi32
        buf = ctypes.c_void_p()
        size = wintypes.DWORD()
        ok = wtsapi.WTSQuerySessionInformationW(
            WTS_CURRENT_SERVER_HANDLE,
            session_id,
            WTS_SESSION_INFO_EX,
            ctypes.byref(buf),
            ctypes.byref(size),
        )
        if not ok or not buf.value:
            return None
        try:
            fields = (ctypes.c_int32 * 5).from_address(buf.value)
            return int(fields[3]), int(fields[4])
        finally:
            wtsapi.WTSFreeMemory(buf)
    except Exception:
        return None


# Phiên người dùng hiện tại có đang khóa hoặc đã ngắt kết nối không (gọi từ Tray):
# 1. Đọc trạng thái phiên của chính tiến trình qua WTS.
# 2. Khóa khi cờ = LOCK hoặc phiên đã ngắt kết nối; không đọc được thì coi là chưa khóa.
def is_current_session_locked_wts() -> bool:
    """Kiểm tra phiên của chính tiến trình đang ở màn hình khóa hoặc đã bị ngắt kết nối.

    Ví dụ Output: True khi bấm Start > tên tài khoản > Lock trong Hyper-V.
    """
    info = query_wts_session(WTS_CURRENT_SESSION)
    if info is None:
        return False
    state, flags = info
    return state == WTS_DISCONNECTED or flags == WTS_SESSIONSTATE_LOCK


# Trạng thái khóa tin cậy dùng cho Tray: OpenInputDesktop HOẶC cờ khóa của WTS
def is_user_session_locked() -> bool:
    """Phiên người dùng đang khóa theo ít nhất một trong hai phép đo độc lập.

    Ví dụ Output: True (đang ở màn hình khóa), False (đang dùng máy)
    """
    return is_workstation_locked() or is_current_session_locked_wts()


class _WtsSessionInfo(ctypes.Structure):
    """Cấu trúc WTS_SESSION_INFOW trả về từ WTSEnumerateSessionsW."""

    _fields_ = [
        ("SessionId", ctypes.c_uint32),
        ("pWinStationName", ctypes.c_wchar_p),
        ("State", ctypes.c_int32),
    ]


# Service (Session 0) hỏi: có phiên người dùng nào đang hoạt động VÀ chưa khóa không?
# 1. Liệt kê các phiên, chỉ xét phiên ở trạng thái Active (bỏ Session 0).
# 2. Có ít nhất một phiên chưa khóa -> True; không còn phiên nào -> False; lỗi API -> None.
def has_active_unlocked_user_session() -> bool | None:
    """Cho biết có người đang thực sự ngồi dùng máy (phiên Active, chưa khóa) hay không.

    Là phép đo độc lập với Tray nên vẫn đúng khi Tray báo sai hoặc không chạy.

    Ví dụ Output: False khi đang ở màn hình khóa / đã ngắt kết nối / chưa đăng nhập;
        True khi đang dùng; None khi không gọi được API (không được dùng để chặn).
    """
    if sys.platform != "win32":
        return None
    try:
        wtsapi = ctypes.windll.wtsapi32
        sessions = ctypes.POINTER(_WtsSessionInfo)()
        count = ctypes.c_uint32(0)
        if not wtsapi.WTSEnumerateSessionsW(
            WTS_CURRENT_SERVER_HANDLE, 0, 1, ctypes.byref(sessions), ctypes.byref(count)
        ):
            return None
        try:
            for i in range(count.value):
                info = sessions[i]
                if info.SessionId == 0 or info.State != WTS_ACTIVE:
                    continue
                ex = query_wts_session(info.SessionId)
                if ex is None or ex[1] != WTS_SESSIONSTATE_LOCK:
                    return True
            return False
        finally:
            wtsapi.WTSFreeMemory(sessions)
    except Exception:
        return None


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
        if override_session_locked:
            return True
        # Service tự đối chiếu qua WTS: Tray báo "chưa khóa" nhưng thực tế đang ở màn hình khóa
        # (hoặc đã ngắt kết nối) thì vẫn phải dừng trừ giờ.
        if self._hook_os and is_session_zero() and has_active_unlocked_user_session() is False:
            return True
        if override_session_locked is not None:
            return False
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
