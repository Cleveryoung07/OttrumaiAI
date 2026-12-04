from datetime import datetime, timezone

from diagnostics.unified import run_unified_diagnosis
from models.system import Component, Connection, SystemDefinition
from models.telemetry import Reading


def _system():
    return SystemDefinition(
        system="demo",
        components=[
            Component(id="sensor", type="sensor"),
            Component(id="esp32", type="microcontroller")
        ],
        connections=[Connection(source="sensor", target="esp32")]
    )


def _readings():
    now = datetime.now(timezone.utc)
    return [
        Reading(layer="sensor", value=24.0, unit="C", timestamp=now, status="error"),
        Reading(layer="esp32", value=24.0, unit="C", timestamp=now, status="ok")
    ]


def test_links_code_and_telemetry_on_explicit_component_path():
    result = run_unified_diagnosis(
        readings=_readings(),
        system=_system(),
        source_files=[{
            "path": "firmware/sensor/driver.cpp",
            "content": 'const char* password = "supersecret123";'
        }]
    )
    assert result["status"] == "combined_findings_detected"
    assert result["summary"]["components_with_combined_evidence"] == 1
    link = result["evidence_links"][0]
    assert link["component"] == "sensor"
    assert link["telemetry_fault_types"] == ["telemetry_failure"]
    assert link["causation_confirmed"] is False


def test_unmatched_code_finding_is_not_guessed_to_component():
    result = run_unified_diagnosis(
        readings=_readings(),
        system=_system(),
        source_files=[{
            "path": "backend/app.py",
            "content": "requests.get(url, verify=False)"
        }]
    )
    assert result["summary"]["unmapped_code_finding_count"] == 1
    assert result["evidence_links"] == []


def test_code_only_report_is_supported():
    healthy = [
        Reading(
            layer=component,
            value=10.0,
            unit="C",
            timestamp=datetime.now(timezone.utc),
            status="ok"
        )
        for component in ("sensor", "esp32")
    ]
    result = run_unified_diagnosis(
        readings=healthy,
        system=_system(),
        source_files=[{
            "path": "firmware/sensor/driver.cpp",
            "content": "void loop() { delay(5000); }"
        }]
    )
    assert result["status"] == "code_findings_only"
    assert result["summary"]["code_finding_count"] == 1


if __name__ == "__main__":
    test_links_code_and_telemetry_on_explicit_component_path()
    test_unmatched_code_finding_is_not_guessed_to_component()
    test_code_only_report_is_supported()
    print("All unified diagnostic tests passed.")
