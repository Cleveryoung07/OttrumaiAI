from collections import OrderedDict, deque
from threading import Lock

from models.mqtt_message import MqttTelemetryMessage
from models.telemetry import Reading

class TelemetryBuffer:
    """Thread-safe bounded recent-message buffer with bounded deduplication."""

    def __init__(self, capacity: int = 1000, dedup_capacity: int | None = None):
        if capacity < 1:
            raise ValueError("capacity must be at least 1")
        self.capacity = capacity
        self.dedup_capacity = capacity * 2 if dedup_capacity is None else dedup_capacity
        if self.dedup_capacity < 1:
            raise ValueError("dedup_capacity must be at least 1")
        self._messages = deque(maxlen=capacity)
        self._message_ids = OrderedDict()
        self._lock = Lock()
        self.accepted_count = 0
        self.duplicate_count = 0
        self.malformed_count = 0

    def add(self, message: MqttTelemetryMessage) -> bool:
        with self._lock:
            dedup_key = (message.system, message.message_id)
            if dedup_key in self._message_ids:
                self.duplicate_count += 1
                return False
            self._messages.append(message)
            self._message_ids[dedup_key] = None
            if len(self._message_ids) > self.dedup_capacity:
                self._message_ids.popitem(last=False)
            self.accepted_count += 1
            return True

    def record_malformed(self) -> None:
        with self._lock:
            self.malformed_count += 1

    def snapshot(self, system: str | None = None) -> list[MqttTelemetryMessage]:
        with self._lock:
            messages = list(self._messages)
        if system is not None:
            messages = [item for item in messages if item.system == system]
        return messages

    def latest_readings(self, system: str) -> tuple[str | None, list[Reading]]:
        messages = self.snapshot(system=system)
        if not messages:
            return None, []
        sensor_type = messages[-1].sensor_type
        latest_by_layer = {}
        for message in messages:
            if message.sensor_type != sensor_type:
                continue
            # Prefer the most recently received observation so delayed data is
            # still visible to the quality analyzer instead of being hidden by
            # a previously received reading with a newer timestamp.
            latest_by_layer[message.reading.layer] = message.reading
        return sensor_type, list(latest_by_layer.values())

    def stats(self) -> dict:
        with self._lock:
            return {
                "buffered_count": len(self._messages),
                "capacity": self.capacity,
                "accepted_count": self.accepted_count,
                "duplicate_count": self.duplicate_count,
                "malformed_count": self.malformed_count,
            }
