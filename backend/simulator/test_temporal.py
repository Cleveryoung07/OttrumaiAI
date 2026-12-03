from datetime import datetime, timedelta, timezone

from models.telemetry import Reading, TelemetryData
from diagnostics.temporal import analyze_temporal_order
from simulator.system_simulator import SystemSimulator


def test_historical_fault_onset_and_dependency_order():
    simulator = SystemSimulator()
    snapshots = simulator.generate_historical_scenario()
    graph = {
        "sensor": ["esp32"], "esp32": ["mqtt"], "mqtt": ["api"],
        "api": ["database"], "database": ["frontend"], "frontend": []
    }
    result = analyze_temporal_order(
        snapshots[-1], graph=graph, historical_snapshots=snapshots[:-1]
    )
    assert result["snapshot_count"] == 4
    assert result["first_fault_by_component"]["sensor"]["snapshot_index"] == 1
    assert result["first_fault_by_component"]["esp32"]["snapshot_index"] == 2
    assert result["first_fault_by_component"]["mqtt"]["snapshot_index"] == 3
    assert result["temporal_relationship_count"] >= 2
    assert all(not item["causation_confirmed"] for item in result["temporal_relationships"])


def test_missing_and_future_timestamps_are_reported():
    now = datetime.now(timezone.utc)
    telemetry = TelemetryData(system="test", sensor_type="temperature", readings=[
        Reading(layer="sensor", value=20, unit="C", timestamp=None),
        Reading(layer="api", value=20, unit="C", timestamp=now + timedelta(minutes=1))
    ])
    result = analyze_temporal_order(telemetry, now=now)
    issues = {item["issue"] for item in result["timestamp_issues"]}
    assert "missing_timestamp" in issues
    assert "future_timestamp" in issues


def test_stale_telemetry_only_checks_current_snapshot():
    now = datetime.now(timezone.utc)
    old_snapshot = TelemetryData(system="test", sensor_type="temperature", readings=[
        Reading(layer="sensor", value=20, unit="C", timestamp=now - timedelta(minutes=2))
    ])
    current = TelemetryData(system="test", sensor_type="temperature", readings=[
        Reading(layer="sensor", value=20, unit="C", timestamp=now - timedelta(seconds=1))
    ])
    result = analyze_temporal_order(current, historical_snapshots=[old_snapshot], now=now)
    assert result["stale_telemetry"] == []


if __name__ == "__main__":
    test_historical_fault_onset_and_dependency_order()
    test_missing_and_future_timestamps_are_reported()
    test_stale_telemetry_only_checks_current_snapshot()
    print("All temporal analysis tests passed.")
