import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import main
from models.mqtt_message import MqttTelemetryMessage
from mqtt.buffer import TelemetryBuffer
from mqtt.subscriber import MqttSubscriber

def payload(message_id="one", layer="sensor", value=24.0):
    return {
        "message_id": message_id,
        "system": "demo",
        "sensor_type": "temperature",
        "reading": {
            "layer": layer,
            "value": value,
            "unit": "C",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "status": "ok",
        },
    }

def message(data):
    return SimpleNamespace(payload=data)

class FakeClient:
    def __init__(self, *args, **kwargs):
        self.subscriptions = []
        self.started = False
        self.disconnected = False

    def reconnect_delay_set(self, **kwargs): pass
    def connect_async(self, *args, **kwargs): pass
    def loop_start(self): self.started = True
    def loop_stop(self): self.started = False
    def disconnect(self): self.disconnected = True
    def subscribe(self, topic, qos):
        self.subscriptions.append((topic, qos))
        return 0, 1

def subscriber_fixture():
    buffer = TelemetryBuffer(capacity=2)

    holder = {}

    subscriber = MqttSubscriber(buffer, client_factory=lambda *a, **k: holder.setdefault("client", FakeClient()))

    return buffer, subscriber, holder

def test_schema_rejects_naive_timestamps_extra_fields_and_nonfinite_values():
    data = payload()
    data["reading"]["timestamp"] = "2026-01-01T00:00:00"
    with pytest.raises(ValueError):
        MqttTelemetryMessage.model_validate(data)
    data = payload()
    data["unexpected"] = True
    with pytest.raises(ValueError):
        MqttTelemetryMessage.model_validate(data)
    data = payload(value=float("nan"))
    with pytest.raises(ValueError):
        MqttTelemetryMessage.model_validate(data)
    data = payload()
    data["reading"]["unexpected"] = "rejected"
    with pytest.raises(ValueError):
        MqttTelemetryMessage.model_validate(data)

def test_buffer_is_bounded_and_deduplicates_message_ids():
    buffer = TelemetryBuffer(capacity=2)
    assert buffer.add(MqttTelemetryMessage.model_validate(payload("a")))

    assert not buffer.add(MqttTelemetryMessage.model_validate(payload("a")))

    buffer.add(MqttTelemetryMessage.model_validate(payload("b", "esp32")))

    buffer.add(MqttTelemetryMessage.model_validate(payload("c", "mqtt")))

    assert [item.message_id for item in buffer.snapshot()] == ["b", "c"]

    assert buffer.stats() == {
        "buffered_count": 2, "capacity": 2, "accepted_count": 3,
        "duplicate_count": 1, "malformed_count": 0,
    }

def test_duplicate_ids_are_scoped_to_the_publishing_system():
    buffer = TelemetryBuffer()
    first = payload("shared-id")
    second = payload("shared-id")
    second["system"] = "another-system"
    assert buffer.add(MqttTelemetryMessage.model_validate(first))
    assert buffer.add(MqttTelemetryMessage.model_validate(second))
    assert buffer.stats()["duplicate_count"] == 0
    assert len(buffer.snapshot()) == 2

def test_subscriber_lifecycle_subscribes_reconnects_and_stops_cleanly():
    buffer, subscriber, holder = subscriber_fixture()

    subscriber.start()

    subscriber.start()

    client = holder["client"]

    assert client.started

    subscriber._on_connect(client, None, {}, SimpleNamespace(is_failure=False))

    assert client.subscriptions == [("ottrumai/telemetry", 1)]

    assert subscriber.status()["connected"]

    subscriber._on_disconnect(client, None, reason_code=None)

    assert not subscriber.status()["connected"]

    subscriber.stop()

    subscriber.stop()

    assert client.disconnected and not client.started


def test_failed_subscriber_start_cleans_up_the_client():
    client = FakeClient()

    def failing_client(*args, **kwargs):
        client.connect_async = lambda *a, **k: (_ for _ in ()).throw(OSError("offline"))
        return client

    subscriber = MqttSubscriber(TelemetryBuffer(), client_factory=failing_client)
    with pytest.raises(OSError):
        subscriber.start()
    assert client.disconnected
    assert not subscriber.status()["enabled"]

def test_subscriber_accepts_valid_messages_and_counts_duplicate_and_bad_messages():
    buffer, subscriber, _ = subscriber_fixture()

    valid = message(json.dumps(payload()).encode())

    subscriber._on_message(None, None, valid)

    subscriber._on_message(None, None, valid)

    subscriber._on_message(None, None, message(b"not-json"))

    subscriber._on_message(None, None, message(b"\xff"))

    subscriber._on_message(None, None, message(b" " * 65537))

    assert buffer.stats() == {
        "buffered_count": 1, "capacity": 2, "accepted_count": 1,
        "duplicate_count": 1, "malformed_count": 3,
    }

def test_latest_readings_select_latest_per_layer_for_system():
    buffer = TelemetryBuffer()

    first = payload("1", "sensor")

    first["reading"]["timestamp"] = "2026-01-01T00:00:00+00:00"

    second = payload("2", "sensor")

    second["reading"]["timestamp"] = "2026-01-02T00:00:00+00:00"

    other = payload("3", "esp32")

    buffer.add(MqttTelemetryMessage.model_validate(first))

    buffer.add(MqttTelemetryMessage.model_validate(second))

    buffer.add(MqttTelemetryMessage.model_validate(other))

    sensor_type, readings = buffer.latest_readings("demo")

    assert sensor_type == "temperature"

    assert {item.layer: item.value for item in readings}["sensor"] == 24.0

    assert len(readings) == 2


def test_later_arriving_stale_reading_remains_visible_for_quality_diagnosis():
    buffer = TelemetryBuffer()
    fresh = payload("fresh", "api")
    stale = payload("stale", "api")
    stale["reading"]["timestamp"] = "2020-01-01T00:00:00+00:00"
    buffer.add(MqttTelemetryMessage.model_validate(fresh))
    buffer.add(MqttTelemetryMessage.model_validate(stale))
    _, readings = buffer.latest_readings("demo")
    assert readings[0].timestamp.year == 2020

def test_api_lifespan_preserves_routes_and_exposes_live_data(monkeypatch):
    buffer = TelemetryBuffer()

    class StubSubscriber:
        def __init__(self, target): self.target = target
        def start(self):
            self.target.add(MqttTelemetryMessage.model_validate(payload("one", "sensor")))
            self.target.add(MqttTelemetryMessage.model_validate(payload("two", "esp32")))
        def stop(self): self.stopped = True
        def status(self): return {"enabled": True, "connected": True}

    monkeypatch.setattr(main, "TelemetryBuffer", lambda capacity, store=None: buffer)

    monkeypatch.setattr(main, "MqttSubscriber", StubSubscriber)
    with TestClient(main.app) as client:
        assert client.get("/").status_code == 200
        assert client.get("/telemetry/live").json()["buffer"]["buffered_count"] == 2
        assert len(client.get("/telemetry/live?limit=1").json()["messages"]) == 1
        assert client.post("/system/graph", json={
            "system": "demo",
            "components": [{"id": "sensor", "type": "sensor"}, {"id": "esp32", "type": "mcu"}],
            "connections": [{"source": "sensor", "target": "esp32"}],
        }).status_code == 200
        response = client.post("/diagnose/live", json={
            "system_definition": {
                "system": "demo",
                "components": [{"id": "sensor", "type": "sensor"}, {"id": "esp32", "type": "mcu"}],
                "connections": [{"source": "sensor", "target": "esp32"}],
            },
            "sensor_type": "temperature",
            "source_files": [],
        })
        assert response.status_code == 200, response.text
        assert response.json()["reading_count"] == 2
        assert response.json()["diagnosis"]["telemetry_diagnosis"]["status"] == "healthy"
        telemetry = {
            "system": "demo", "sensor_type": "temperature",
            "readings": [
                {"layer": layer, "value": 24, "unit": "C",
                 "timestamp": datetime.now(timezone.utc).isoformat(), "status": "ok"}
                for layer in ("sensor", "esp32")
            ],
        }
        base = {
            "system_definition": {
                "system": "demo",
                "components": [{"id": "sensor", "type": "sensor"}, {"id": "esp32", "type": "mcu"}],
                "connections": [{"source": "sensor", "target": "esp32"}],
            },
            "telemetry": telemetry,
        }
        assert client.post("/diagnose", json=base).json()["diagnosis"]["status"] == "healthy"
        assert client.post("/diagnose/unified", json={**base, "source_files": []}).status_code == 200
        assert client.post("/analyze-code", json={"source_files": [{"path": "a.py", "content": ""}]}).status_code == 200

def test_live_diagnosis_reports_empty_buffer_and_sensor_type_conflict(monkeypatch, tmp_path):
    # Keep this test isolated from the developer's persistent telemetry database.
    monkeypatch.setenv("OTTRUMAI_TELEMETRY_DB", str(tmp_path / "empty-buffer.db"))
    class EmptySubscriber:
        def __init__(self, target): pass
        def start(self): pass
        def stop(self): pass
        def status(self): return {"enabled": True, "connected": False}

    monkeypatch.setattr(main, "MqttSubscriber", EmptySubscriber)

    request = {
        "system_definition": {"system": "demo", "components": [], "connections": []},
        "sensor_type": "temperature",
    }

    with TestClient(main.app) as client:
        assert client.post("/diagnose/live", json=request).status_code == 503

def test_live_diagnosis_returns_conflict_for_wrong_sensor_type(monkeypatch):
    class StubSubscriber:
        def __init__(self, target): self.target = target
        def start(self):
            self.target.add(MqttTelemetryMessage.model_validate(payload("one", "sensor")))
        def stop(self): pass
        def status(self): return {"enabled": True, "connected": False}

    monkeypatch.setattr(main, "MqttSubscriber", StubSubscriber)
    request = {
        "system_definition": {"system": "demo", "components": [], "connections": []},
        "sensor_type": "humidity",
    }
    with TestClient(main.app) as client:
        assert client.post("/diagnose/live", json=request).status_code == 409

def test_api_stays_available_when_mqtt_subscriber_start_fails(monkeypatch):
    class BrokenSubscriber:
        def __init__(self, target): self.target = target
        def start(self): raise OSError("broker unavailable")
        def stop(self): self.stopped = True
        def status(self): return {"enabled": False, "connected": False}

    monkeypatch.setattr(main, "MqttSubscriber", BrokenSubscriber)
    with TestClient(main.app) as client:
        assert client.get("/").status_code == 200
