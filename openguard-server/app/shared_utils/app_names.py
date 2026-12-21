"""Ánh xạ tên tệp thực thi (.exe) sang tên hiển thị thân thiện cho người dùng.

Ưu tiên tra cứu theo thứ tự:
1. Bảng mapping chuẩn ``APP_DISPLAY_NAMES`` (nhất quán trên cả Agent và Server).
2. Danh bạ ``overrides`` do thiết bị của trẻ báo lên (tên đọc từ file ``.exe`` thật trên máy).
3. Metadata ``FileDescription`` / ``ProductName`` trong PE header của file ``.exe`` trên Windows.
4. Chuẩn hóa fallback từ tên file (bỏ ``.exe``, thay ``_``/``-`` bằng khoảng trắng).

Ví dụ khi không có trong ``APP_DISPLAY_NAMES``:
- ``r5apex.exe`` -> đọc ``FileDescription`` / ``overrides`` -> ``"Apex Legends"``.
- ``my_custom-app.exe`` (thiếu PE metadata) -> fallback -> ``"My Custom App"``.
- Đổi tên ``notepad.exe`` -> ``game.exe``: PE vẫn đọc ra ``"Notepad"`` (chặn vẫn theo SHA-256).
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from functools import lru_cache

# Bảng ánh xạ tên tiến trình viết thường -> tên ứng dụng hiển thị thân thiện
APP_DISPLAY_NAMES: dict[str, str] = {
    # Trình duyệt web
    "msedge.exe": "Microsoft Edge",
    "msedgewebview2.exe": "Microsoft Edge WebView2",
    "chrome.exe": "Google Chrome",
    "firefox.exe": "Mozilla Firefox",
    "brave.exe": "Brave",
    "opera.exe": "Opera",
    "operagx.exe": "Opera GX",
    "coccoc.exe": "Cốc Cốc",
    "browser.exe": "Cốc Cốc",
    # Game & Launcher
    "dota.exe": "Dota",
    "dota2.exe": "Dota 2",
    "steam.exe": "Steam",
    "steamwebhelper.exe": "Steam",
    "epicgameslauncher.exe": "Epic Games Launcher",
    "riotclientservices.exe": "Riot Client",
    "valorant.exe": "VALORANT",
    "valorant-win64-shipping.exe": "VALORANT",
    "leagueclient.exe": "League of Legends",
    "leagueclientux.exe": "League of Legends",
    "league of legends.exe": "League of Legends",
    "robloxplayerbeta.exe": "Roblox",
    "robloxstudio.exe": "Roblox Studio",
    "minecraft.exe": "Minecraft",
    "javaw.exe": "Minecraft (Java)",
    "cs2.exe": "Counter-Strike 2",
    "csgo.exe": "Counter-Strike",
    "genshinimpact.exe": "Genshin Impact",
    "gta5.exe": "Grand Theft Auto V",
    "fortniteclient-win64-shipping.exe": "Fortnite",
    "pubg.exe": "PUBG",
    "tslgame.exe": "PUBG",
    # Giao tiếp, mạng xã hội & giải trí
    "discord.exe": "Discord",
    "zalo.exe": "Zalo",
    "telegram.exe": "Telegram",
    "messenger.exe": "Messenger",
    "whatsapp.exe": "WhatsApp",
    "teams.exe": "Microsoft Teams",
    "ms-teams.exe": "Microsoft Teams",
    "zoom.exe": "Zoom",
    "skype.exe": "Skype",
    "spotify.exe": "Spotify",
    "vlc.exe": "VLC Media Player",
    "obs64.exe": "OBS Studio",
    # Học tập, văn phòng & lập trình
    "code.exe": "Visual Studio Code",
    "winword.exe": "Microsoft Word",
    "excel.exe": "Microsoft Excel",
    "powerpnt.exe": "Microsoft PowerPoint",
    "onenote.exe": "Microsoft OneNote",
    "outlook.exe": "Microsoft Outlook",
    "olk.exe": "Microsoft Outlook",
    "notepad.exe": "Notepad",
    "notepad++.exe": "Notepad++",
    "pycharm64.exe": "PyCharm",
    "idea64.exe": "IntelliJ IDEA",
    "acrord32.exe": "Adobe Acrobat Reader",
    "acrobat.exe": "Adobe Acrobat",
    # Hệ thống Windows
    "explorer.exe": "File Explorer",
    "taskmgr.exe": "Task Manager",
    "cmd.exe": "Command Prompt",
    "powershell.exe": "Windows PowerShell",
    "pwsh.exe": "PowerShell",
    "windowsterminal.exe": "Windows Terminal",
    "wt.exe": "Windows Terminal",
    "mspaint.exe": "Paint",
    "calc.exe": "Calculator",
    "calculator.exe": "Calculator",
    "calculatorapp.exe": "Calculator",
    "snippingtool.exe": "Snipping Tool",
    "control.exe": "Control Panel",
    "systemsettings.exe": "Windows Settings",
    "searchapp.exe": "Windows Search",
    "searchui.exe": "Windows Search",
    "searchhost.exe": "Windows Search",
    "startmenuexperiencehost.exe": "Start Menu",
    "shellexperiencehost.exe": "Windows Shell",
    "lockapp.exe": "Lock Screen",
    "logonui.exe": "Sign-in Screen",
    "applicationframehost.exe": "Windows App",
    "dllhost.exe": "Windows Host Process",
    "rundll32.exe": "Windows Host Process",
    "textinputhost.exe": "Touch Keyboard",
    "mmc.exe": "Microsoft Management Console",
    "regedit.exe": "Registry Editor",
    "msiexec.exe": "Windows Installer",
    "msixpackagetool.exe": "MSIX Packaging Tool",
    "wordpad.exe": "WordPad",
    "write.exe": "WordPad",
    "magnify.exe": "Magnifier",
    "osk.exe": "On-Screen Keyboard",
    "vmconnect.exe": "Hyper-V Virtual Machine Connection",
    # App Microsoft Store / UWP (tên tiến trình thật bên trong ApplicationFrameHost)
    "solitaire.exe": "Microsoft Solitaire Collection",
    "minecraft.windows.exe": "Minecraft",
    "winstore.app.exe": "Microsoft Store",
    "microsoft.photos.exe": "Photos",
    "photosapp.exe": "Photos",
    "video.ui.exe": "Movies & TV",
    "music.ui.exe": "Groove Music",
    "hxoutlook.exe": "Mail",
    "hxcalendarappimm.exe": "Calendar",
    "windowscamera.exe": "Camera",
    "xboxapp.exe": "Xbox",
    "xboxpcapp.exe": "Xbox",
    "gamebar.exe": "Xbox Game Bar",
    "screensketch.exe": "Snip & Sketch",
    "microsoft.msn.weather.exe": "Weather",
    "microsoft.notes.exe": "Sticky Notes",
    "stickynotes.exe": "Sticky Notes",
    "paint3d.exe": "Paint 3D",
    "wwahost.exe": "Microsoft Store App",
    "yourphone.exe": "Phone Link",
    "phoneexperiencehost.exe": "Phone Link",
    # OpenGuard Kids
    "ogkagenttray.exe": "OpenGuard Kids Tray",
    "ogkagent.exe": "OpenGuard Kids Agent",
}


@lru_cache(maxsize=256)
def _read_windows_file_description(exe_path: str) -> str | None:
    """Đọc ``FileDescription`` hoặc ``ProductName`` từ PE VersionInfo trên Windows.

    Ví dụ Input: exe_path="C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
    Ví dụ Output: "Microsoft Edge" (hoặc None nếu không đọc được)
    """
    if sys.platform != "win32" or not exe_path or not os.path.isfile(exe_path):
        return None
    try:
        import win32api  # type: ignore[import-untyped]

        trans_list = win32api.GetFileVersionInfo(exe_path, r"\VarFileInfo\Translation")
        candidates: list[tuple[int, int]] = list(trans_list) if trans_list else []
        candidates.extend([(0x0409, 0x04B0), (0x0409, 0x04E4), (0x0000, 0x04B0)])

        for lang, codepage in candidates:
            for field in ("FileDescription", "ProductName"):
                key = f"\\StringFileInfo\\{lang:04x}{codepage:04x}\\{field}"
                try:
                    val = win32api.GetFileVersionInfo(exe_path, key)
                except Exception:
                    val = None
                if isinstance(val, str):
                    cleaned = val.strip()
                    if cleaned and not cleaned.lower().endswith(".exe"):
                        return cleaned
    except Exception:
        return None
    return None


def _fallback_pretty_name(base_name: str) -> str:
    """Chuẩn hóa tên file ``.exe`` chưa có trong bảng mapping thành dạng dễ đọc.

    Ví dụ Input: base_name="my_custom-app.exe"
    Ví dụ Output: "My Custom App"
    """
    stem = base_name[:-4] if base_name.lower().endswith(".exe") else base_name
    words = stem.replace("_", " ").replace("-", " ").split()
    if not words:
        return base_name
    return " ".join(w.capitalize() if w.islower() else w for w in words)


def resolve_app_display_name(
    process_name: str,
    exe_path: str | None = None,
    overrides: Mapping[str, str] | None = None,
) -> str:
    """Chuyển tên tiến trình (ví dụ ``dota.exe``, ``msedge.exe``) sang tên hiển thị thân thiện.

    ``overrides`` là danh bạ ``{tên_tiến_trình_viết_thường: tên_hiển_thị}`` do Agent báo lên;
    chỉ được dùng khi bảng chuẩn không có tên đó.

    Ví dụ Input: process_name="r5apex.exe", overrides={"r5apex.exe": "Apex Legends"}
    Ví dụ Output: "Apex Legends"
    """
    raw = (process_name or "").strip()
    if not raw:
        return "Application"

    base = os.path.basename(raw.replace("\\", "/"))
    if not base:
        return raw
    key = base.lower()

    if key in APP_DISPLAY_NAMES:
        return APP_DISPLAY_NAMES[key]

    if overrides:
        reported = overrides.get(key)
        if reported:
            return reported

    if exe_path:
        desc = _read_windows_file_description(exe_path)
        if desc:
            return desc

    return _fallback_pretty_name(base)
