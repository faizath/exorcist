"""Entry point: python code/main.py [--dataset DIR] [--requests CSV] [--output CSV]."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ghost_audit.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
