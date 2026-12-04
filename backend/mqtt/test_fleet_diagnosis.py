from datetime import datetime, timedelta, timezone
import sqlite3

from fastapi.testclient import TestClient

import main
from models.mqtt_message import MqttTelemetryMessage


def packet(device_id, message_id, layer, status="ok", value=24):
    return MqttTelemetryMessage.model_validate({
        "message_id": message_id,
        "system": "fleet-demo",
        "device_id": device_id,
        "sensor_type": "temperature",
        "reading": {
            "layer": layer,
            "value": value,
            "unit": "C",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "status": status,
        },
    })


def test_fleet_diagnosis_isolates_fault_to_its_originating_device(monkeypatch, tmp_path):
    monkeypatch.setenv("OTTRUMAI_TELEMETRY_DB", str(tmp_path / "fleet.db"))

    class StubSubscriber:
        def __init__(self, target):
            self.target = target

        def start(self):
            for device_id, fault_status in (
                ("device-healthy", "ok"),
                ("device-faulty", "error"),
            ):
                self.target.add(packet(device_id, f"{device_id}-sensor", "sensor"))
                self.target.add(packet(
                    device_id, f"{device_id}-esp32", "esp32",
                    status=fault_status,
                ))

        def stop(self):
            pass

        def status(self):
            return {"enabled": True, "connected": True}

    monkeypatch.setattr(main, "MqttSubscriber", StubSubscriber)
    request = {
        "system_definition": {
            "system": "fleet-demo",
            "components": [
                {"id": "sensor", "type": "sensor"},
                {"id": "esp32", "type": "microcontroller"},
            ],
            "connections": [{"source": "sensor", "target": "esp32"}],
        },
        "sensor_type": "temperature",
        "source_files": [],
    }

    with TestClient(main.app) as client:
        response = client.post("/diagnose/fleet", json=request)

    assert response.status_code == 200, response.text
    report = response.json()
    assert report["device_count"] == 2
    assert report["healthy_device_count"] == 1
    assert report["anomalous_device_count"] == 1
    assert report["isolation_policy"] == (
        "independent_device_diagnoses_no_cross_device_evidence"
    )
    results = {item["device_id"]: item for item in report["devices"]}
    assert results["device-healthy"]["status"] == "healthy"
    assert results["device-faulty"]["status"] == "anomaly_detected"
    assert results["device-healthy"]["diagnosis"]["telemetry_diagnosis"]["status"] == "healthy"
    assert results["device-faulty"]["diagnosis"]["telemetry_diagnosis"]["status"] != "healthy"


def test_fleet_diagnosis_reports_sensor_type_conflicts_without_mixing(monkeypatch, tmp_path):
    monkeypatch.setenv("OTTRUMAI_TELEMETRY_DB", str(tmp_path / "fleet.db"))

    class StubSubscriber:
        def __init__(self, target):
            self.target = target

        def start(self):
            self.target.add(packet("temperature-device", "t1", "sensor"))
            humidity = packet("humidity-device", "h1", "sensor")
            humidity = humidity.model_copy(update={"sensor_type": "humidity"})
            self.target.add(humidity)

        def stop(self):
            pass

        def status(self):
            return {"enabled": True, "connected": True}

    monkeypatch.setattr(main, "MqttSubscriber", StubSubscriber)
    request = {
        "system_definition": {
            "system": "fleet-demo",
            "components": [{"id": "sensor", "type": "sensor"}],
            "connections": [],
        },
        "sensor_type": "temperature",
        "source_files": [],
    }
    with TestClient(main.app) as client:
        response = client.post("/diagnose/fleet", json=request)
    assert response.status_code == 200, response.text
    results = {item["device_id"]: item for item in response.json()["devices"]}
    assert results["temperature-device"]["status"] == "healthy"
    assert results["humidity-device"]["status"] == "sensor_type_conflict"
    assert results["humidity-device"]["diagnosis"] is None



def test_fleet_keeps_stale_devices_visible_but_excludes_them_from_live_diagnosis(monkeypatch, tmp_path):
    database = tmp_path / "fleet-stale.db"
    monkeypatch.setenv("OTTRUMAI_TELEMETRY_DB", str(database))
    monkeypatch.setenv("MQTT_DEVICE_ONLINE_TTL_SECONDS", "30")

    class StubSubscriber:
        def __init__(self, target):
            self.target = target

        def start(self):
            self.target.add(packet("device-went-offline", "old-1", "sensor"))

        def stop(self):
            pass

        def status(self):
            return {"enabled": True, "connected": True}

    monkeypatch.setattr(main, "MqttSubscriber", StubSubscriber)
    request = {
        "system_definition": {
            "system": "fleet-demo",
            "components": [{"id": "sensor", "type": "sensor"}],
            "connections": [],
        },
        "sensor_type": "temperature",
        "source_files": [],
    }

    with TestClient(main.app) as client:
        with sqlite3.connect(database) as db:
            db.execute(
                "UPDATE telemetry SET received_at = ? WHERE system = ? AND device_id = ?",
                ((datetime.now(timezone.utc) - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S"),
                 "fleet-demo", "device-went-offline"),
            )
            db.commit()

        response = client.post("/diagnose/fleet", json=request)
        devices_response = client.get("/telemetry/devices?system=fleet-demo")

    assert response.status_code == 200, response.text
    report = response.json()
    assert report["device_count"] == 1
    assert report["online_device_count"] == 0
    assert report["offline_device_count"] == 1
    assert report["healthy_device_count"] == 0
    assert report["anomalous_device_count"] == 0
    device = report["devices"][0]
    assert device["device_id"] == "device-went-offline"
    assert device["status"] == "offline"
    assert device["diagnosis"] is None

    listed = devices_response.json()["devices"][0]
    assert listed["presence"] == "offline"
    assert listed["is_online"] is False
