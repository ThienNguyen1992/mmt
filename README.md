# OpenGuard Kids

Ứng dụng hỗ trợ quản lý việc sử dụng máy tính của trẻ em — *"Công cụ đồng hành, không phải phần mềm theo dõi lén"*.

## Cấu trúc các project thành phần

- `openguard-server/` — Backend API (FastAPI + SQLite WAL + TLS 1.2+ + WebSocket + Ed25519)
- `openguard-agent/` — Windows Service (`OGKAgent`), DNS Proxy `127.0.0.1:53`, App Controller, Firewall & Tray UI (`OGKAgentTray`)
- `openguard-web/` — Frontend React 19 + Vite SPA cho Admin, Phụ huynh & Chế độ Trẻ em (`child-view`)
- `docs/` & `guide/` — Tài liệu thiết kế (ERD, API Contract, Báo cáo) & Bộ hướng dẫn cài đặt, kiểm thử, chi tiết từng module

Hai mã nguồn Python (`openguard-server/` và `openguard-agent/`) hoạt động hoàn toàn độc lập với `.venv`, `pyproject.toml`, `pytest.ini`, `README.md` riêng; 4 tiện ích logic chung (`app_names.py`, `policy_history.py`, `request_limits.py`, `schedule_utils.py`) được đặt tại `shared_utils/` ở cả hai phía và kiểm tra đồng bộ tự động qua `pytest`.
