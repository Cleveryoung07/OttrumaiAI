from datetime import datetime, timedelta, timezone

from diagnostics.unified import run_unified_diagnosis
from models.system import SystemDefinition
from models.telemetry import Reading
from simulator.system_simulator import SystemSimulator


def _run(readings, simulator, now):
    return run_unified_diagnosis(
        readings=readings,
        system=simulator.system,
        source_files=[{"path": "notes/readme.txt", "content": "No executable source."}],
        quality_now=now
    )


def _fixture():
    simulator = SystemSimulator()
    now = datetime.now(timezone.utc)
    telemetry = simulator.generate_telemetry(timestamp=now)
    return simulator, now, telemetry.readings


def test_unified_report_includes_clean_quality_status():
    simulator, now, readings = _fixture()
    report = _run(readings, simulator, now)
    assert report["telemetry_quality_status"] == "clean"
    assert report["summary"]["telemetry_quality_finding_count"] == 0
    assert report["telemetry_quality"]["findings"] == []


def test_unified_report_surfaces_missing_timestamp():
    simulator, now, readings = _fixture()
    readings[0] = readings[0].model_copy(update={"timestamp": None})
    report = _run(readings, simulator, now)
    assert report["telemetry_quality_status"] == "quality_issues_detected"
    assert any(
        item["type"] == "missing_timestamp"
        for item in report["telemetry_quality"]["findings"]
    )


def test_unified_report_surfaces_unit_inconsistency():
    simulator, now, readings = _fixture()
    readings[1] = readings[1].model_copy(update={"unit": "F"})
    report = _run(readings, simulator, now)
    assert any(
        item["type"] == "unit_inconsistency"
        for item in report["telemetry_quality"]["findings"]
    )


def test_unified_report_surfaces_missing_component_without_mutating_input():
    simulator, now, readings = _fixture()
    original_count = len(readings)
    readings = [reading for reading in readings if reading.layer != "mqtt"]
    report = _run(readings, simulator, now)
    assert len(readings) == original_count - 1
    assert any(
        item["type"] == "missing_component" and item["component"] == "mqtt"
        for item in report["telemetry_quality"]["findings"]
    )


def test_non_telemetry_infrastructure_is_not_flagged_as_missing():
    now = datetime.now(timezone.utc)
    system = SystemDefinition(
        system="single-device",
        components=[
            {"id": "esp32", "type": "microcontroller", "telemetry_expected": True},
            {"id": "mqtt", "type": "message_broker"},
            {"id": "api", "type": "backend"},
            {"id": "database", "type": "database"},
            {"id": "frontend", "type": "frontend"},
        ],
        connections=[]
    )
    report = run_unified_diagnosis(
        readings=[Reading(layer="esp32", value=24, unit="C", timestamp=now)],
        system=system,
        source_files=[],
        quality_now=now
    )
    missing = [
        item["component"]
        for item in report["telemetry_quality"]["findings"]
        if item["type"] == "missing_component"
    ]
    assert missing == []
    assert report["telemetry_diagnosis"]["fault_count"] == 0


def test_quality_findings_do_not_replace_existing_diagnostic_status():
    simulator, now, readings = _fixture()
    readings[0] = readings[0].model_copy(update={"timestamp": None})
    report = _run(readings, simulator, now)
    assert "status" in report
    assert "telemetry_status" in report
    assert "telemetry_diagnosis" in report
    assert report["summary"]["telemetry_quality_finding_count"] >= 1


if __name__ == "__main__":
    tests = [
        test_unified_report_includes_clean_quality_status,
        test_unified_report_surfaces_missing_timestamp,
        test_unified_report_surfaces_unit_inconsistency,
        test_unified_report_surfaces_missing_component_without_mutating_input,
        test_quality_findings_do_not_replace_existing_diagnostic_status,
        test_non_telemetry_infrastructure_is_not_flagged_as_missing
    ]
    for test in tests:
        test()
    print("All unified telemetry quality integration tests passed.")
