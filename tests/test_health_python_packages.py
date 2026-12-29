from __future__ import annotations

from app.health.checks import _python_packages_health_check, run_health_checks


def test_python_packages_health_check_when_installed() -> None:
    result = _python_packages_health_check()
    assert result.name == "python_packages"
    assert result.ok is True
    assert "installed" in result.detail.lower()


def test_run_health_checks_includes_python_packages() -> None:
    names = {result.name for result in run_health_checks()}
    assert "python_packages" in names
