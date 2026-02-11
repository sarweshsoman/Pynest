"""Smoke tests to ensure the top-level package and basic API import correctly."""

import importlib


def test_import_pynest() -> None:
    mod = importlib.import_module("pynest")
    assert hasattr(mod, "nest")
    assert hasattr(mod, "load_parts_from_svg")
