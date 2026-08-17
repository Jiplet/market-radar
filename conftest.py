"""Make sure the repo root (and so the radar package) is importable regardless of
how pytest is invoked (python -m pytest, plain pytest, from a different cwd)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
