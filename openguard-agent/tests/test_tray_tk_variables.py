"""Biến Tk (StringVar...) phải gắn đúng cửa sổ của nó.

Tray mở nhiều cửa sổ Tk trên các luồng riêng (thông báo, "Hôm nay em đã dùng gì?", nhiệm vụ).
``tk.StringVar()`` không có ``master`` sẽ gắn vào cửa sổ Tk mở TRƯỚC, nên nhãn của cửa sổ sau
hiện trống trơn (lỗi thẻ thời gian trống trên dashboard của trẻ).
"""

from __future__ import annotations

import re
from pathlib import Path

TRAY_DIR = Path(__file__).resolve().parents[1] / "agent" / "tray"
_VAR_CALL = re.compile(r"\b(?:tk\.)?(StringVar|IntVar|BooleanVar|DoubleVar)\(([^)]*)\)")


def test_every_tk_variable_in_tray_has_explicit_master() -> None:
    missing = []
    for path in TRAY_DIR.glob("*.py"):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for m in _VAR_CALL.finditer(line):
                if "master=" not in m.group(2):
                    missing.append(f"{path.name}:{lineno}: {line.strip()}")
    assert not missing, "Thiếu master= cho biến Tk:\n" + "\n".join(missing)
