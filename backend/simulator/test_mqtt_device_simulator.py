from datetime import datetime, timedelta, timezone
import json

import pytest

from models.mqtt_message import MqttTelemetryMessage
from diagnostics.unified import run_unified_diagnosis
from simulator.system_simulator import SystemSimulator
from simulator.mqtt_device_simulator import (
    PIPELINE_LAYERS,
    build_messages,
    encode_publications,
)


def test_healthy_default_simulates_full_pipeline_observations():
    messages = build_messages("demo", now=datetime(2026, 1, 1, tzinfo=timezone.utc))
    assert {item["reading"]["layer"] for item in messages} == set(PIPELINE_LAYERS)
    assert all(item["reading"]["status"] == "ok" for item in messages)
    assert {item["device_id"] for item in messages} == {"virtual-esp32-01"}
    for message in messages:
        MqttTelemetryMessage.model_validate(message)


@pytest.mark.parametrize(
    ("scenario", "layer", "expected"),
    [
        ("sensor_failure", "sensor", "error"),
        ("device_failure", "esp32", "error"),
        ("unit_mismatch", "api", "F"),
        ("value_divergence", "api", 240.0),
    ],
)
def test_component_fault_scenarios(scenario, layer, expected):
    messages = build_messages("demo", scenario=scenario)
    fault = next(item["reading"] for item in messages if item["reading"]["layer"] == layer)
    actual = fault["status"] if scenario.endswith("failure") else fault["unit"] if scenario == "unit_mismatch" else fault["value"]
    assert actual == expected
    for message in messages:
        MqttTelemetryMessage.model_validate(message)


def test_stale_scenario_ages_only_the_selected_component():
    now = datetime.now(timezone.utc)
    messages = build_messages("demo", scenario="stale_telemetry", now=now)
    api = next(item["reading"] for item in messages if item["reading"]["layer"] == "api")
    sensor = next(item["reading"] for item in messages if item["reading"]["layer"] == "sensor")
    assert datetime.fromisoformat(api["timestamp"]) == now - timedelta(seconds=15)
    assert datetime.fromisoformat(sensor["timestamp"]) == now


def test_packet_loss_omits_selected_layer_and_validates_target():
    messages = build_messages("demo", scenario="packet_loss", fault_layer="mqtt")
    assert {item["reading"]["layer"] for item in messages} == set(PIPELINE_LAYERS) - {"mqtt"}
    with pytest.raises(ValueError, match="not in the simulated layers"):
        build_messages("demo", scenario="packet_loss", layers=["esp32"], fault_layer="mqtt")


def test_multiple_fault_scenario_injects_distinct_faults():
    messages = build_messages("demo", scenario="multiple_faults")
    readings = {item["reading"]["layer"]: item["reading"] for item in messages}
    assert readings["sensor"]["status"] == "error"
    assert readings["database"]["value"] == 240.0
    assert readings["frontend"]["value"] == 240.0
    assert datetime.fromisoformat(readings["api"]["timestamp"]) < datetime.now(timezone.utc) - timedelta(seconds=10)


def test_duplicate_and_malformed_scenarios_encode_intentional_transport_faults():
    healthy = build_messages("demo")
    duplicate_payloads = encode_publications(healthy, "duplicate_message")
    assert len(duplicate_payloads) == 2
    assert duplicate_payloads[0] == duplicate_payloads[1]
    assert json.loads(duplicate_payloads[0])["message_id"] == healthy[0]["message_id"]
    assert encode_publications(healthy, "malformed_message") == [b'{"message_id":']


def test_invalid_simulation_configuration_is_rejected():
    with pytest.raises(ValueError, match="Unknown scenario"):
        build_messages("demo", scenario="unrecognized")
    with pytest.raises(ValueError, match="finite"):
        build_messages("demo", value=float("nan"))
    with pytest.raises(ValueError, match="multiple_faults requires"):
        build_messages("demo", scenario="multiple_faults", layers=["esp32"])
    with pytest.raises(ValueError, match="device_failure requires"):
        build_messages("demo", scenario="device_failure", layers=["sensor"])
    with pytest.raises(ValueError, match="cannot omit the only"):
        build_messages("demo", scenario="packet_loss", layers=["mqtt"], fault_layer="mqtt")


@pytest.mark.parametrize(
    ("scenario", "expected_fault"),
    [
        ("sensor_failure", "telemetry_failure"),
        ("device_failure", "telemetry_failure"),
        ("stale_telemetry", "stale_telemetry"),
        ("value_divergence", "value_divergence"),
        ("unit_mismatch", "unit_mismatch"),
        ("packet_loss", "missing_telemetry"),
    ],
)
def test_fault_scenarios_reach_existing_unified_diagnosis(scenario, expected_fault):
    system = SystemSimulator().system
    messages = build_messages(system.system, scenario=scenario)
    readings = [MqttTelemetryMessage.model_validate(item).reading for item in messages]
    report = run_unified_diagnosis(readings, system, source_files=[])
    detected = {
        fault["fault_type"]
        for fault in report["telemetry_diagnosis"].get("faults", [])
    }
    assert expected_fault in detected
