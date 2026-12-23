"""Dashboard facts agree with an independent plain-pandas recomputation from the raw CSV files."""

import importlib.util
from pathlib import Path


def test_dashboard_numbers_match_independent_recomputation():
    path = Path(__file__).resolve().parents[1] / "scripts" / "verify_numbers.py"
    spec = importlib.util.spec_from_file_location("verify_numbers", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main() == 0
