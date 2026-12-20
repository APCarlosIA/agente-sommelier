"""Smoke test: the package is installed and importable."""

import sommelier


def test_package_is_importable() -> None:
    assert sommelier.__doc__
