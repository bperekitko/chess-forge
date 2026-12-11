import asyncio
from pathlib import Path
from uuid import UUID

import chess.engine
import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from test_configuration import HEADERS, run_app
from test_engines import GitHub
from test_uci_analysis import REQUEST, check_dead, wait_for_go
from test_uci_analysis import app_client as app_client
from test_uci_analysis import hardware as hardware
from test_uci_analysis import peer as peer

from backend.modules.engines import benchmark, binary, service, thermal
from backend.modules.engines.benchmark import Measurements, recommend
from backend.modules.engines.hardware import (
    MIB,
    Hardware,
    ThermalChannel,
    cpu_counters,
    cpu_percent,
    detect_hardware,
    thermal_channels,
)
from backend.modules.engines.releases import EngineError
from backend.modules.engines.resources import PRESETS, Settings, resolve_resources

ROOT = "/api/engines"
CONFIG = f"{ROOT}/resources"
ANALYSIS = f"{ROOT}/analysis"
BENCH = f"{ROOT}/benchmarks"
ACTIVE = f"{BENCH}/active"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def write_files(root: Path, files: dict[str, str]) -> None:
    for name, value in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)


@pytest.mark.parametrize("unified", [True, False])
def test_hardware_resolves_parent_cgroup_limits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, unified: bool
) -> None:
    proc, sys, mount = (tmp_path / name for name in ("proc", "sys", "groups"))
    monkeypatch.setattr("os.sched_getaffinity", lambda _: set(range(1, 7)))
    write_files(
        proc,
        {
            "cpuinfo": "\n\n".join(
                f"processor: {cpu}\nmodel name: Test CPU\nphysical id: 0\ncore id: {cpu // 2}"
                for cpu in range(8)
            ),
            "meminfo": "MemTotal: 8388608 kB\nMemAvailable: 5242880 kB",
            "stat": "cpu 100 0 50 850 0 0 0 0 0 0\ncpu0 0",
        },
    )
    write_files(sys, {"devices/system/cpu/online": "0-7"})
    controllers = "cpu,memory,cpuset"
    if unified:
        write_files(
            proc,
            {
                "self/cgroup": "0::/slice/worker",
                "self/mountinfo": f"1 0 0:1 / {mount} ro - cgroup2 cgroup rw",
            },
        )
        write_files(
            mount,
            {
                "slice/cpu.max": "250000 100000",
                "slice/worker/cpu.max": "max 100000",
                "slice/cpuset.cpus.effective": "2-4",
                "slice/memory.max": str(1024 * MIB),
                "slice/memory.current": str(640 * MIB),
                "slice/worker/memory.max": "max",
            },
        )
    else:
        write_files(
            proc,
            {
                "self/cgroup": f"1:{controllers}:/slice/worker",
                "self/mountinfo": f"1 0 0:1 /slice {mount} ro - cgroup cgroup rw,{controllers}",
            },
        )
        write_files(
            mount,
            {
                "cpu.cfs_quota_us": "250000",
                "cpu.cfs_period_us": "100000",
                "worker/cpu.cfs_quota_us": "-1",
                "cpuset.cpus": "2-4",
                "memory.limit_in_bytes": str(1024 * MIB),
                "memory.usage_in_bytes": str(640 * MIB),
            },
        )
    result = detect_hardware(proc, sys)
    assert (result.cpu_model, result.physical_cores, result.logical_threads) == ("Test CPU", 4, 8)
    assert (result.affinity_threads, result.effective_threads, result.cpu_capacity) == (6, 2, 2.5)
    assert result.effective_ram_total_bytes == 1024 * MIB
    assert result.effective_ram_available_bytes == 384 * MIB
    assert result.ram_utilization_percent == 37.5 and result.cpu_temperature_c is None
    counters = cpu_counters(proc / "stat")
    assert counters == (150, 1000)
    assert cpu_percent(counters, (180, 1100)) == 30
    assert cpu_percent(counters, counters) is None
    write_files(
        sys, {"class/hwmon/hwmon0/name": "coretemp", "class/hwmon/hwmon0/temp1_input": "52000"}
    )
    later = detect_hardware(proc, sys)
    assert later.cpu_temperature_c == 52 and later.fingerprint == result.fingerprint


def test_thermal_thresholds_use_their_own_channel(tmp_path: Path) -> None:
    write_files(
        tmp_path,
        {
            "class/hwmon/hwmon0/name": "coretemp",
            "class/hwmon/hwmon0/temp1_label": "Package id 0",
            "class/hwmon/hwmon0/temp1_input": "95000",
            "class/hwmon/hwmon0/temp1_crit": "100000",
            "class/hwmon/hwmon0/temp1_max": "92000",
            "class/hwmon/hwmon1/name": "k10temp",
            "class/hwmon/hwmon1/temp1_label": "Tctl",
            "class/hwmon/hwmon1/temp1_input": "115000",
            "class/thermal/thermal_zone0/type": "x86_pkg_temp",
            "class/thermal/thermal_zone0/temp": "95000",
            "class/thermal/thermal_zone1/type": "cpu-thermal",
            "class/thermal/thermal_zone1/temp": "89000",
        },
    )
    channels = thermal_channels(tmp_path)
    assert len(channels) == 2
    status, peak = thermal.read_thermal(channels)
    assert status.level == "warning" and status.source == "fallback"
    assert (status.warning_c, status.stop_c, peak) == (80, 90, 95)
    fallback = tmp_path / "class/thermal/thermal_zone1/temp"
    fallback.write_text("90000")
    assert thermal.read_thermal(channels)[0].level == "critical"
    fallback.write_text("70000")
    status, _ = thermal.read_thermal(channels)
    assert status.level == "warning" and (status.warning_c, status.stop_c) == (90, 98)
    (tmp_path / "class/hwmon/hwmon0/temp1_input").write_text("98000")
    assert thermal.read_thermal(channels)[0].level == "critical"
    assert thermal.read_thermal([]) == (thermal.ThermalStatus(), None)


@pytest.mark.anyio
async def test_cooldown_has_a_bounded_wait_when_warning_persists(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sensor = tmp_path / "temperature"
    sensor.write_text("94000")
    clock = 0.0
    waits = []

    async def sleep(seconds: float) -> None:
        nonlocal clock
        waits.append(seconds)
        clock += seconds

    monkeypatch.setattr(thermal, "monotonic", lambda: clock)
    monkeypatch.setattr(asyncio, "sleep", sleep)
    monkeypatch.setattr(thermal, "SAMPLE_SECONDS", 0.25)
    readings: list[thermal.ThermalStatus] = []
    monitor = thermal.ThermalMonitor(
        [ThermalChannel(sensor, "test CPU", 100, None, "hwmon_critical")], readings.append
    )
    await monitor.cooldown()
    assert waits[0] == thermal.MIN_COOLDOWN_SECONDS
    assert clock == thermal.MAX_COOLDOWN_SECONDS
    assert readings and all(sample.level == "warning" for sample in readings)


def options() -> chess.engine.UciOptionMap[chess.engine.Option]:
    result: chess.engine.UciOptionMap[chess.engine.Option] = chess.engine.UciOptionMap()
    result["Threads"] = chess.engine.Option("Threads", "spin", 1, 1, 4, None)
    result["Hash"] = chess.engine.Option("Hash", "spin", 16, 1, 512, None)
    return result


def test_profiles_round_down_and_limit_effective_resources(hardware: Hardware) -> None:
    test_hardware = hardware.model_copy(update={"effective_threads": 7})
    limits = options()
    expected = {
        "eco": (1, 128),
        "balanced": (3, 256),
        "performance": (5, 512),
        "maximum": (7, 1024),
    }
    for profile, (threads, hash_mib) in expected.items():
        settings = Settings.model_validate({"profile": profile})
        result = resolve_resources(settings, test_hardware, limits)
        assert result.requested.model_dump() == {"threads": threads, "hash_mib": hash_mib}
        assert result.effective.model_dump() == {
            "threads": min(threads, 4),
            "hash_mib": min(hash_mib, 512),
        }
    constrained = test_hardware.model_copy(update={"effective_ram_available_bytes": 592 * MIB})
    result = resolve_resources(Settings(), constrained, limits)
    assert result.profile == "balanced"
    assert result.effective.hash_mib == 64 and result.adjustments == ["Hash"]
    with pytest.raises(EngineError) as error:
        resolve_resources(Settings(profile="custom", threads=3, hash_mib=65), constrained, limits)
    assert error.value.code == "unsafe_custom"
    low_memory = constrained.model_copy(update={"effective_ram_available_bytes": 500 * MIB})
    result = resolve_resources(Settings(profile="maximum"), low_memory, limits)
    assert result.effective.model_dump() == {"threads": 2, "hash_mib": 20}
    assert result.adjustments == ["Threads", "Hash"]
    unavailable = low_memory.model_copy(update={"effective_ram_available_bytes": 400 * MIB})
    with pytest.raises(EngineError) as error:
        resolve_resources(Settings(), unavailable, limits)
    assert error.value.code == "resource_budget"
    del limits["Hash"]
    with pytest.raises(EngineError) as error:
        resolve_resources(Settings(), hardware, limits)
    assert error.value.code == "resource_options"


def test_recommendation_is_deterministic_and_accounts_for_cost(hardware: Hardware) -> None:
    eco = Measurements(
        resources=resolve_resources(Settings(profile="eco"), hardware, options()),
        nps=1000,
        duration_seconds=10,
        nodes=10000,
        depth=16,
        cpu_utilization_percent=20,
        peak_engine_memory_bytes=160 * MIB,
        available_memory_bytes=hardware.ram_available_bytes,
        cpu_temperature_c=None,
        duration_variability_percent=1,
    )
    balanced = eco.model_copy(
        update={
            "resources": resolve_resources(Settings(), hardware, options()),
            "nps": 1100,
            "duration_seconds": 9.2,
            "cpu_utilization_percent": 45,
            "peak_engine_memory_bytes": 310 * MIB,
        }
    )
    performance = eco.model_copy(
        update={
            "nps": 2000,
            "duration_seconds": 6,
            "cpu_temperature_c": 93,
            "thermal_warning": True,
        }
    )
    maximum = eco.model_copy(
        update={
            "nps": 3000,
            "duration_seconds": 3,
            "peak_engine_memory_bytes": hardware.ram_available_bytes,
        }
    )
    choice, exclusions = recommend(
        {"maximum": maximum, "performance": performance, "balanced": balanced, "eco": eco}, hardware
    )
    assert choice and choice.profile == "eco" and "unavailable" in choice.explanation
    assert exclusions == {"performance": "thermal_warning", "maximum": "resource_budget"}
    better = balanced.model_copy(update={"nps": 900, "duration_seconds": 8})
    choice, _ = recommend({"balanced": better, "eco": eco}, hardware)
    assert choice and choice.profile == "balanced" and "20.0%" in choice.explanation
    small = balanced.model_copy(update={"cpu_utilization_percent": 21, "duration_seconds": 9.6})
    choice, _ = recommend({"balanced": small, "eco": eco}, hardware)
    assert choice and choice.profile == "eco"
    uncertain = better.model_copy(
        update={
            "duration_seconds": 9.2,
            "duration_variability_percent": 11,
            "cpu_utilization_percent": 21,
        }
    )
    choice, _ = recommend({"balanced": uncertain, "eco": eco}, hardware)
    assert choice and choice.profile == "eco"
    without_nps = better.model_copy(update={"nps": None})
    choice, _ = recommend({"eco": eco, "balanced": without_nps}, hardware)
    assert choice and choice.profile == "balanced"
    noisy = eco.model_copy(update={"duration_variability_percent": 30})
    choice, exclusions = recommend({"eco": noisy, "performance": performance}, hardware)
    assert choice is None and exclusions["eco"] == "unstable_duration"
    different_depth = eco.model_copy(update={"depth": benchmark.DEPTH - 1})
    assert recommend({"eco": different_depth}, hardware)[0] is None
    interrupted_sensor = eco.model_copy(update={"thermal_coverage_incomplete": True})
    assert recommend({"eco": interrupted_sensor}, hardware)[1]["eco"] == "thermal_coverage"
    assert recommend({"performance": performance}, hardware)[0] is None


@pytest.mark.anyio
async def test_profile_requires_explicit_selection_and_survives_restart(tmp_path: Path) -> None:
    database = tmp_path / "resources.sqlite3"
    async with run_app(database) as client:
        assert (await client.get(CONFIG)).json()["requested"]["profile"] == "balanced"
        assert (
            await client.put(CONFIG, headers=HEADERS, json={"profile": "maximum"})
        ).status_code == 422
        assert (
            await client.put(CONFIG, json={"confirmed": True, "profile": "maximum"})
        ).status_code == 403
        assert (
            await client.put(
                CONFIG, headers=HEADERS, json={"confirmed": True, "profile": "maximum"}
            )
        ).raise_for_status().json()["resolved"] is None
        assert (await client.post(BENCH, json={"confirmed": True})).status_code == 403
        assert (await client.get(ACTIVE)).status_code == 404
        assert (await client.get(f"{ROOT}/hardware")).is_success
    async with run_app(database) as client:
        assert (await client.get(CONFIG)).json()["requested"]["profile"] == "maximum"
        assert (await client.get("/api/planner/calendar/dashboard")).is_success


async def select_current(client: AsyncClient, app: FastAPI, executable: Path) -> None:
    response = await client.post(
        f"{ROOT}/selection", json={"path": str(executable), "confirmed": True}
    )
    assert response.status_code == 202
    await asyncio.wait_for(app.state.engines.task, 5)
    assert app.state.engines.job.status == "completed"


@pytest.mark.anyio
async def test_custom_resources_apply_and_revalidate_after_restore(
    app_client: tuple[FastAPI, AsyncClient, GitHub],
    peer: tuple[Path, Path, Path],
    hardware: Hardware,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, client, _ = app_client
    executable, trace, _ = peer
    custom = {"profile": "custom", "threads": 3, "hash_mib": 192, "confirmed": True}
    saved = (await client.put(CONFIG, json=custom)).raise_for_status().json()
    assert saved["resolved"]["effective"] == {"threads": 3, "hash_mib": 192}
    for overrides in ({"threads": 9}, {"hash_mib": 1025}):
        fault = await client.put(CONFIG, json=custom | overrides)
        assert fault.status_code == 422 and fault.json()["detail"]["code"] == "unsafe_custom"
    result = (await client.post(ANALYSIS, json=REQUEST)).raise_for_status().json()
    assert result["resources"] == saved["resolved"]
    commands = trace.read_text().splitlines()
    go = next(index for index, command in enumerate(commands) if command.startswith("go "))
    assert "setoption name Threads value 3" in commands[:go]
    assert "setoption name Hash value 192" in commands[:go]

    archive = (await client.post("/api/backups")).raise_for_status().json()["id"]
    switched = (
        await client.put(CONFIG, json={"profile": "eco", "confirmed": True})
    ).raise_for_status()
    assert switched.json()["saved_custom"] == {"threads": 3, "hash_mib": 192}
    preview = (await client.post(f"/api/backups/{archive}/preview")).raise_for_status().json()
    restore = await client.post("/api/backups/restore", json={"token": preview["token"]})
    assert restore.status_code == 204
    assert (await client.get(CONFIG)).json()["requested"] == saved["requested"]
    exported = (await client.get("/api/backups/export")).raise_for_status().json()["tables"]
    assert exported["engine_resource_settings"] == [{"singleton": 1, **saved["requested"]}]
    assert (await client.post(ANALYSIS, json=REQUEST)).json()["detail"]["code"] == "unvalidated"
    monkeypatch.setattr(service, "validate_uci", binary.validate_uci)
    await select_current(client, app, executable)
    limited = hardware.model_copy(update={"effective_threads": 2})
    with monkeypatch.context() as constrained:
        constrained.setattr(service, "detect_hardware", lambda: limited)
        rejected = await client.post(ANALYSIS, json=REQUEST)
        assert rejected.status_code == 422 and rejected.json()["detail"]["code"] == "unsafe_custom"
    (await client.post(ANALYSIS, json=REQUEST)).raise_for_status()


async def start_benchmark(client: AsyncClient) -> UUID:
    response = await client.post(BENCH, json={"confirmed": True})
    assert response.status_code == 202
    return UUID(response.json()["id"])


@pytest.mark.anyio
async def test_benchmark_workload_history_and_stale_results(
    app_client: tuple[FastAPI, AsyncClient, GitHub],
    peer: tuple[Path, Path, Path],
    hardware: Hardware,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, client, _ = app_client
    executable, trace, mode = peer
    mode.write_text("benchmark")
    monkeypatch.setattr(benchmark, "thermal_channels", list)
    monkeypatch.setattr(thermal, "MIN_COOLDOWN_SECONDS", 0)
    identity = await start_benchmark(client)
    await asyncio.wait_for(app.state.engines.benchmark_task, 10)
    progress = (await client.get(ACTIVE)).raise_for_status().json()
    assert progress["status"] == "completed"
    per_block = len(benchmark.POSITIONS) * 2
    assert progress["completed_searches"] == progress["total_searches"] == benchmark.TOTAL_SEARCHES
    view = (await client.get(f"{BENCH}/{identity}")).raise_for_status().json()
    assert view["stale_reasons"] == [] and view["selected_profile"] == "balanced"
    record = view["result"]
    assert record["engine"]["sha256"] == app.state.engines.analysis_selection()[0].sha256
    assert record["hardware"]["fingerprint"] == hardware.fingerprint
    assert record["methodology_version"] == benchmark.METHODOLOGY
    assert record["recommendation_policy_version"] == benchmark.RECOMMENDATION_POLICY
    assert record["positions"] == list(benchmark.POSITIONS)
    assert list(record["profiles"]) == list(PRESETS)
    orders = record["profile_orders"]
    assert all(set(at_position) == set(PRESETS) for at_position in zip(*orders, strict=True))
    assert len({(a, b) for order in orders for a, b in zip(order, order[1:], strict=False)}) == 12
    assert progress["thermal"]["level"] == "unavailable"
    for profile, metrics in record["profiles"].items():
        assert metrics["resources"]["profile"] == profile
        assert (
            metrics["nps"] == 84 and metrics["nodes"] == 42 and metrics["depth"] == benchmark.DEPTH
        )
        assert metrics["cpu_temperature_c"] is None and metrics["peak_engine_memory_bytes"] > 0
    commands = trace.read_text().splitlines()
    assert commands.count(f"go depth {benchmark.DEPTH}") == benchmark.TOTAL_SEARCHES
    assert commands.count("ucinewgame") == benchmark.TOTAL_SEARCHES
    blocks = trace.read_text().split("pid ")[1:]
    assert len(blocks) == 4 * benchmark.REPETITIONS
    for commands_for_block, profile in zip(
        blocks, (profile for order in orders for profile in order), strict=True
    ):
        assert f"setoption name Hash value {PRESETS[profile][1]}" in commands_for_block
        assert commands_for_block.count("ucinewgame") == per_block
    for line in commands:
        if line.startswith("pid "):
            check_dead(int(line.split()[1]))

    archive = (await client.post("/api/backups")).raise_for_status().json()["id"]
    exported = (await client.get("/api/backups/export")).raise_for_status().json()["tables"]
    assert exported["engine_benchmark"][0]["result"] == record
    with monkeypatch.context() as changed:
        changed.setattr(service, "METHODOLOGY", benchmark.METHODOLOGY + 1)
        changed.setattr(service, "RECOMMENDATION_POLICY", benchmark.RECOMMENDATION_POLICY + 1)
        changed.setattr(
            service,
            "detect_hardware",
            lambda: hardware.model_copy(update={"fingerprint": "changed"}),
        )
        executable.write_text("changed")
        stale = (await client.get(BENCH)).raise_for_status().json()[0]
        assert stale["stale_reasons"] == [
            "engine",
            "hardware",
            "methodology",
            "recommendation_policy",
        ]
        assert stale["recommendation"] is None and stale["result"] == record
    preview = (await client.post(f"/api/backups/{archive}/preview")).raise_for_status().json()
    assert (
        await client.post("/api/backups/restore", json={"token": preview["token"]})
    ).status_code == 204
    assert (await client.get(f"{BENCH}/{identity}")).raise_for_status().json()["result"] == record


@pytest.mark.anyio
async def test_critical_heat_reaps_engine_during_warmup(
    app_client: tuple[FastAPI, AsyncClient, GitHub],
    peer: tuple[Path, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, client, _ = app_client
    _, trace, mode = peer
    sensor = tmp_path / "temperature"
    sensor.write_text("94000")
    monkeypatch.setattr(
        benchmark,
        "thermal_channels",
        lambda: [ThermalChannel(sensor, "test CPU", 100, None, "hwmon_critical")],
    )
    monkeypatch.setattr(thermal, "SAMPLE_SECONDS", 0.02)
    mode.write_text("stall")
    await start_benchmark(client)
    await wait_for_go(trace, 1)
    pid = int(trace.read_text().splitlines()[0].split()[1])
    progress = (await client.get(ACTIVE)).raise_for_status().json()
    assert progress["status"] == "running" and progress["thermal"]["level"] == "warning"
    assert progress["completed_searches"] == 0
    sensor.write_text("98000")
    await asyncio.wait_for(app.state.engines.benchmark_task, 5)
    progress = (await client.get(ACTIVE)).raise_for_status().json()
    assert progress["status"] == "failed" and progress["error"]["code"] == "thermal_critical"
    assert progress["thermal"]["stop_c"] == 98 and progress["thermal"]["level"] == "critical"
    assert progress["completed_searches"] == 0
    check_dead(pid)
    assert (await client.get(BENCH)).json() == []
    assert (await client.get(CONFIG)).json()["requested"]["profile"] == "balanced"
    mode.write_text("normal")
    assert (await client.post(ANALYSIS, json=REQUEST)).is_success


@pytest.mark.anyio
async def test_benchmark_cancellation_during_restore_and_failure_cleanup(
    app_client: tuple[FastAPI, AsyncClient, GitHub],
    peer: tuple[Path, Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(benchmark, "thermal_channels", list)
    app, client, _ = app_client
    executable, trace, mode = peer
    (await client.put(CONFIG, json={"profile": "eco", "confirmed": True})).raise_for_status()
    archive = (await client.post("/api/backups")).raise_for_status().json()["id"]
    preview = (await client.post(f"/api/backups/{archive}/preview")).raise_for_status().json()
    mode.write_text("stall")
    await start_benchmark(client)
    await wait_for_go(trace, 1)
    pid = int(
        [line for line in trace.read_text().splitlines() if line.startswith("pid ")][-1].split()[1]
    )
    assert (await client.post(ANALYSIS, json=REQUEST)).status_code == 409
    assert (
        await client.put(CONFIG, json={"profile": "maximum", "confirmed": True})
    ).status_code == 409
    assert (
        await client.post(f"{ROOT}/selection", json={"path": str(executable), "confirmed": True})
    ).status_code == 409
    assert (await client.post(BENCH, json={"confirmed": True})).status_code == 409
    assert (await client.get("/api/planner/calendar/dashboard")).is_success
    restore = asyncio.create_task(
        client.post("/api/backups/restore", json={"token": preview["token"]})
    )
    try:
        async with asyncio.timeout(5):
            while not app.state.engines.gate.restoring:
                await asyncio.sleep(0.01)
        assert not restore.done()
        assert (await client.delete(ACTIVE)).status_code == 204
        assert (await asyncio.wait_for(restore, 5)).status_code == 204
    finally:
        mode.write_text("crash")
        await asyncio.gather(restore, return_exceptions=True)
    check_dead(pid)
    assert (await client.get(BENCH)).json() == []
    monkeypatch.setattr(service, "validate_uci", binary.validate_uci)
    await select_current(client, app, executable)
    await start_benchmark(client)
    await asyncio.wait_for(app.state.engines.benchmark_task, 5)
    failed = (await client.get(ACTIVE)).raise_for_status().json()
    assert failed["status"] == "failed" and failed["error"]["code"] == "engine_terminated"
    mode.write_text("stall")
    with monkeypatch.context() as limited:
        limited.setattr(benchmark, "DEADLINE", 1)
        await start_benchmark(client)
        await wait_for_go(trace, 3)
        await asyncio.wait_for(app.state.engines.benchmark_task, 5)
    timed_out = (await client.get(ACTIVE)).raise_for_status().json()
    assert timed_out["status"] == "failed" and timed_out["error"]["code"] == "benchmark_timeout"
    for line in trace.read_text().splitlines():
        if line.startswith("pid "):
            check_dead(int(line.split()[1]))
    assert (await client.get(CONFIG)).json()["requested"]["profile"] == "eco"
    mode.write_text("normal")
    assert (await client.post(ANALYSIS, json=REQUEST)).raise_for_status().json()["resources"][
        "profile"
    ] == "eco"
