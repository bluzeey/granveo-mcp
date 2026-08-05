"""Pytest configuration for Granveo tests."""

import sys
from pathlib import Path

# Add services and packages to path for test imports
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "services" / "core"))
sys.path.insert(0, str(ROOT / "packages" / "contracts" / "src"))
sys.path.insert(0, str(ROOT / "packages" / "policy" / "src"))
sys.path.insert(0, str(ROOT / "packages" / "provenance" / "src"))
sys.path.insert(0, str(ROOT / "packages" / "observability" / "src"))
