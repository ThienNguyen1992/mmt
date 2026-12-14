"""Cấu hình logger xoay vòng tệp tin (RotatingFileHandler) và luồng console cho Agent."""

import logging
import os
from logging.handlers import RotatingFileHandler

from agent.core import config as agent_config


def get_logger(name: str = "ogk_agent") -> logging.Logger:
    """Khởi tạo hoặc lấy lại Logger chuẩn có ghi ra console và tệp `logs/agent.log`.

    Ví dụ Input: name="sync_client"
    Ví dụ Output: Đối tượng logging.Logger đã gắn StreamHandler và RotatingFileHandler
    """
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(fmt)
    logger.addHandler(stream_handler)

    try:
        agent_config.ensure_app_data_dir()
        log_dir = os.path.join(agent_config.DATA_DIR, "logs")
        os.makedirs(log_dir, exist_ok=True)
        file_handler = RotatingFileHandler(
            os.path.join(log_dir, "agent.log"),
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setFormatter(fmt)
        logger.addHandler(file_handler)
    except OSError:
        pass  # trong môi trường unit test không có quyền ghi ProgramData

    return logger
