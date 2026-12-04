from datetime import datetime, timedelta, timezone

from diagnostics.robustness import analyze_telemetry_quality
from models.telemetry import Reading
from simulator.system_simulator import SystemSimulator


def _fixture():
    simulator = SystemSimulator()
    now = datetime.now(timezone.utc)
    telemetry = simulator.generate_telemetry(timestamp=now)
    return simulator, now, telemetry.readings


def test_clean_telemetry_has_no_quality_findings():
    simulator, now, readings = _fixture()
    report = analyze_telemetry_quality(readings, simulator.system, now=now)
    assert report["status"] == "clean"
    assert report["finding_count"] == 0


def test_missing_and_naive_timestamps_are_reported():
    simulator, now, readings = _fixture()
    readings[0] = readings[0].model_copy(update={"timestamp": None})
    readings[1] = readings[1].model_copy(
        update={"timestamp": now.replace(tzinfo=None)}
    )
    report = analyze_telemetry_quality(readings, simulator.system, now=now)
    types = {item["type"] for item in report["findings"]}
    assert "missing_timestamp" in types
    assert "naive_timestamp" in types


def test_future_timestamp_is_reported():
    simulator, now, readings = _fixture()
    readings[0] = readings[0].model_copy(
        update={"timestamp": now + timedelta(seconds=10)}
    )
    report = analyze_telemetry_quality(readings, simulator.system, now=now)
    assert any(item["type"] == "future_timestamp" for item in report["findings"])


def test_duplicate_and_conflicting_readings_are_reported():
    simulator, now, readings = _fixture()
    duplicate = readings[0].model_copy(update={"value": 99.0})
    report = analyze_telemetry_quality(
        readings + [duplicate], simulator.system, now=now
    )
    finding = next(
        item for item in report["findings"]
        if item["type"] == "duplicate_component_reading"
    )
    assert finding["component"] == "sensor"
    assert finding["conflicting_values"] is True


def test_connected_unit_inconsistency_is_reported():
    simulator, now, readings = _fixture()
    readings[1] = readings[1].model_copy(update={"unit": "F"})
    report = analyze_telemetry_quality(readings, simulator.system, now=now)
    assert any(
        item["type"] == "unit_inconsistency"
        and item["source_component"] == "sensor"
        and item["target_component"] == "esp32"
        for item in report["findings"]
    )


def test_clock_skew_and_missing_component_are_reported():
    simulator, now, readings = _fixture()
    readings[0] = readings[0].model_copy(
        update={"timestamp": now - timedelta(seconds=20)}
    )
    readings = [reading for reading in readings if reading.layer != "mqtt"]
    report = analyze_telemetry_quality(
        readings, simulator.system, now=now,
        max_clock_skew_seconds=5
    )
    types = {item["type"] for item in report["findings"]}
    assert "clock_skew" in types
    assert "missing_component" in types


def test_analyzer_does_not_mutate_input_readings():
    simulator, now, readings = _fixture()
    original = [(reading.layer, reading.value, reading.unit, reading.timestamp)
                for reading in readings]
    analyze_telemetry_quality(readings, simulator.system, now=now)
    current = [(reading.layer, reading.value, reading.unit, reading.timestamp)
               for reading in readings]
    assert current == original


if __name__ == "__main__":
    tests = [
        test_clean_telemetry_has_no_quality_findings,
        test_missing_and_naive_timestamps_are_reported,
        test_future_timestamp_is_reported,
        test_duplicate_and_conflicting_readings_are_reported,
        test_connected_unit_inconsistency_is_reported,
        test_clock_skew_and_missing_component_are_reported,
        test_analyzer_does_not_mutate_input_readings
    ]
    for test in tests:
        test()
    print("All diagnostic robustness tests passed.")
