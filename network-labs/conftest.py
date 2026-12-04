import sys
from pathlib import Path

LABS_DIR = Path(__file__).resolve().parent
SHARED_DIR = LABS_DIR.parent / "openguard-shared"
AGENT_DIR = LABS_DIR.parent / "openguard-agent"

for p in (LABS_DIR, SHARED_DIR):
    if p.exists() and str(p) not in sys.path:
        sys.path.insert(0, str(p))

if AGENT_DIR.exists() and str(AGENT_DIR) not in sys.path:
    sys.path.append(str(AGENT_DIR))
