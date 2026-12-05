"""Dependencies production needs but a Windows dev machine would not miss."""

from __future__ import annotations

from importlib.metadata import requires


def test_time_zone_data_ships_on_every_platform() -> None:
    """Slim Linux images lack legacy zone names (Asia/Calcutta), which some browsers report."""
    found = [r for r in requires("budbyte-api") or [] if r.startswith("tzdata")]
    assert found
    assert all(";" not in r for r in found)
