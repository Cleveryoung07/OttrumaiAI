from datetime import datetime, timezone
from models.mqtt_message import MqttTelemetryMessage
from mqtt.storage import SQLiteTelemetryStore
from mqtt.buffer import TelemetryBuffer


def packet(message_id, device_id="device-a"):
    return MqttTelemetryMessage.model_validate({
        "message_id": message_id, "system": "demo", "device_id": device_id,
        "sensor_type": "temperature",
        "reading": {"layer": "sensor", "value": 24, "unit": "C",
                    "timestamp": datetime.now(timezone.utc).isoformat(), "status": "ok"}
    })


def test_sqlite_store_survives_reinitialization(tmp_path):
    path = str(tmp_path / "telemetry.db")
    assert SQLiteTelemetryStore(path).add(packet("one"))
    restored = SQLiteTelemetryStore(path).snapshot(system="demo")
    assert len(restored) == 1 and restored[0].message_id == "one"


def test_message_identity_is_scoped_to_device(tmp_path):
    store = SQLiteTelemetryStore(str(tmp_path / "telemetry.db"))
    assert store.add(packet("same", "device-a"))
    assert store.add(packet("same", "device-b"))
    assert not store.add(packet("same", "device-a"))
    assert {d["device_id"] for d in store.devices("demo")} == {"device-a", "device-b"}


def test_buffer_reads_persistent_device_scoped_data(tmp_path):
    path = str(tmp_path / "telemetry.db")
    store = SQLiteTelemetryStore(path)
    store.add(packet("a", "device-a"))
    store.add(packet("b", "device-b"))
    buffer = TelemetryBuffer(store=SQLiteTelemetryStore(path))
    assert len(buffer.snapshot("demo", "device-a")) == 1
    assert len(buffer.devices("demo")) == 2
