"""Tests for OGK-080: standardized agent isolated_agent_dirs fixture avoids ProgramData."""

from __future__ import annotations

from agent.core import config as cfg
from agent.core import local_store


def test_isolated_agent_dirs_uses_tmp_path_and_initializes_schema(isolated_agent_dirs) -> None:
    assert "ProgramData" not in cfg.DATA_DIR
    assert cfg.DATA_DIR == str(isolated_agent_dirs["data_dir"])
    assert cfg.IPC_DIR == str(isolated_agent_dirs["ipc_dir"])
    local_store.set_state("ogk080_probe", "ok")
    assert local_store.get_state("ogk080_probe") == "ok"
