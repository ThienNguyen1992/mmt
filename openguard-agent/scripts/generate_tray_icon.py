"""Generate Windows multi-size .ico icon for OpenGuard Kids Service & Tray EXE builds."""

from __future__ import annotations

import sys
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parents[1]
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

from agent.tray.tray_app import build_tray_icon_image  # noqa: E402


def generate_icon(output_path: Path | None = None) -> Path:
    dest = output_path or (AGENT_DIR / "agent" / "tray" / "icon.ico")
    dest.parent.mkdir(parents=True, exist_ok=True)
    img = build_tray_icon_image(size=64)
    img.save(dest, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])
    return dest


if __name__ == "__main__":
    out = generate_icon()
    print(f"Generated icon at: {out}")
