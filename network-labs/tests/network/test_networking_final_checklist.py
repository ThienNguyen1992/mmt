"""Meta-test ensuring every file in docs/networking_final_checklist.md exists (OGK-112)."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
CHECKLIST_PATH = REPO_ROOT / "docs" / "networking_final_checklist.md"
_BACKTICK_PATH_RE = re.compile(
    r"`((?:openguard-shared|openguard-agent|openguard-server|network-labs|docs)/[A-Za-z0-9_./-]+\.(?:py|md))`"
)


def extract_checklist_paths(markdown_text: str) -> list[str]:
    """Extract unique repo-relative file paths cited inside backticks in the checklist."""
    found: list[str] = []
    seen: set[str] = set()
    for match in _BACKTICK_PATH_RE.finditer(markdown_text):
        rel = match.group(1)
        if rel not in seen:
            seen.add(rel)
            found.append(rel)
    return found


def test_all_referenced_files_in_checklist_exist():
    assert CHECKLIST_PATH.is_file(), f"Missing checklist doc: {CHECKLIST_PATH}"
    text = CHECKLIST_PATH.read_text(encoding="utf-8")
    paths = extract_checklist_paths(text)

    # Sanity check: ensure checklist covers E0-E12 thoroughly (>= 35 file paths)
    assert len(paths) >= 35

    missing = [rel for rel in paths if not (REPO_ROOT / rel).is_file()]
    assert missing == [], f"Checklist references missing files: {missing}"
