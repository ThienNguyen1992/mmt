"""Root conftest exposing shared path constants and non-intrusive markers."""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
SERVER_DIR = ROOT_DIR / "openguard-server"
AGENT_DIR = ROOT_DIR / "openguard-agent"

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
