"""Freeze the rule-defining code before scoring a held-out set, and verify the freeze later.

    python -m scripts.freeze_rules freeze   # writes data/holdout/FREEZE.json
    python -m scripts.freeze_rules verify   # exits 1 if any rule file changed since the freeze

The held-out set only measures real accuracy if nobody tunes rules after reading its results.
Commit FREEZE.json before the holdout posts are first scored, then run "verify" in the same
command that publishes the numbers.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FREEZE_FILE = ROOT / "data" / "holdout" / "FREEZE.json"
RULE_FILES = [
    "backend/app/services/claim_policy.py",
    "backend/app/services/text_intelligence.py",
    "backend/app/services/source_guard.py",
    "backend/app/services/image_intelligence.py",
    "backend/app/seed_glowserum.py",
]


def digest(relative: str) -> str | None:
    path = ROOT / relative
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def current() -> dict[str, str | None]:
    return {name: digest(name) for name in RULE_FILES}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["freeze", "verify"])
    action = parser.parse_args().action
    if action == "freeze":
        FREEZE_FILE.parent.mkdir(parents=True, exist_ok=True)
        payload = {"frozen_at": datetime.now(timezone.utc).isoformat(), "files": current()}
        FREEZE_FILE.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"Frozen {len(RULE_FILES)} files to {FREEZE_FILE}")
        return 0
    if not FREEZE_FILE.is_file():
        print("No FREEZE.json found. Run 'freeze' before scoring the held-out set.", file=sys.stderr)
        return 1
    frozen = json.loads(FREEZE_FILE.read_text(encoding="utf-8"))["files"]
    changed = [name for name, value in current().items() if frozen.get(name) != value]
    if changed:
        print("Rule files changed after the freeze:\n  " + "\n  ".join(changed), file=sys.stderr)
        return 1
    print("Freeze verified: rule files are unchanged since the held-out freeze.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
