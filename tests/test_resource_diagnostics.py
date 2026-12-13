import asyncio
from pathlib import Path

import pytest

from backend.modules.engines.hardware import ThermalChannel
from backend.modules.engines.releases import EngineError
from tools.diagnostics import resources


@pytest.mark.parametrize(
    ("temperature", "samples", "code"),
    [
        (None, 1, "diagnostic_sensor_unavailable"),
        (98, 1, "thermal_critical"),
        (96, resources.NEAR_STOP_LIMIT, "diagnostic_thermal_margin"),
    ],
)
def test_trial_stops_with_production_guard_and_diagnostic_margin(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    temperature: int | None,
    samples: int,
    code: str,
) -> None:
    sensor = tmp_path / "temperature"
    if temperature is not None:
        sensor.write_text(str(temperature * 1000))
    monkeypatch.setattr(
        resources, "thermal_channels", lambda: [ThermalChannel(sensor, "cpu", 100, None, "test")]
    )

    async def verify() -> None:
        monitor = resources.TrialThermal()
        for _ in range(samples - 1):
            assert (await monitor.sample()).level == "warning"
        with pytest.raises(EngineError) as error:
            await monitor.sample()
        assert error.value.code == code

    asyncio.run(verify())


def test_throttle_delta_preserves_unavailable_and_avoids_mirror_sum() -> None:
    first = Path("/cpu0/package_throttle_count")
    second = Path("/cpu1/package_throttle_count")
    before = {first: 100, second: 100}
    after = {first: 104, second: 104}
    assert resources.throttle_delta(before, after, first.name) == 4
    assert resources.throttle_delta(before, after, "core_throttle_count") is None


def test_package_energy_accounts_for_wrap_and_marks_lost_readings_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(resources, "RAPL_PACKAGE", tmp_path)
    (tmp_path / "name").write_text("package-0\n")
    (tmp_path / "max_energy_range_uj").write_text("1000\n")
    counter = tmp_path / "energy_uj"
    counter.write_text("998\n")
    energy = resources.PackageEnergy()
    energy.sample()
    counter.write_text("5\n")
    energy.sample()
    assert energy.total_uj == 7
    counter.unlink()
    energy.sample()
    assert energy.maximum_uj is None
