"""Root conftest exposing shared path constants and non-intrusive markers."""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
SHARED_DIR = ROOT_DIR / "openguard-shared"
SERVER_DIR = ROOT_DIR / "openguard-server"
AGENT_DIR = ROOT_DIR / "openguard-agent"

for p in (ROOT_DIR, SHARED_DIR):
    if p.exists() and str(p) not in sys.path:
        sys.path.insert(0, str(p))
