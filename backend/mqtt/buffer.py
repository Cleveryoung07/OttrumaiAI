from collections import OrderedDict, deque
from threading import Lock

from models.mqtt_message import MqttTelemetryMessage
from models.telemetry import Reading


class TelemetryBuffer:
    """Bounded recent cache with optional durable SQLite backing."""

    def __init__(self, capacity: int = 1000, dedup_capacity: int | None = None, store=None):
        if capacity < 1:
            raise ValueError("capacity must be at least 1")
        self.capacity = capacity
        self.dedup_capacity = capacity * 2 if dedup_capacity is None else dedup_capacity
        if self.dedup_capacity < 1:
            raise ValueError("dedup_capacity must be at least 1")
        self.store = store
        self._messages = deque(maxlen=capacity)
        self._message_ids = OrderedDict()
        self._lock = Lock()
        self.accepted_count = self.duplicate_count = self.malformed_count = 0
        if store is not None:
            for item in store.snapshot(limit=capacity):
                self._remember(item)

    def _remember(self, message):
        key = (message.system, message.device_id, message.message_id)
        self._messages.append(message)
        self._message_ids[key] = None
        while len(self._message_ids) > self.dedup_capacity:
            self._message_ids.popitem(last=False)

    def add(self, message: MqttTelemetryMessage) -> bool:
        with self._lock:
            key = (message.system, message.device_id, message.message_id)
            if key in self._message_ids:
                self.duplicate_count += 1
                return False
            if self.store is not None and not self.store.add(message):
                self.duplicate_count += 1
                return False
            self._remember(message)
            self.accepted_count += 1
            return True

    def record_malformed(self):
        with self._lock:
            self.malformed_count += 1

    def snapshot(self, system: str | None = None, device_id: str | None = None):
        if self.store is not None:
            return self.store.snapshot(system=system, device_id=device_id, limit=self.capacity)
        with self._lock:
            messages = list(self._messages)
        return [m for m in messages if (system is None or m.system == system)
                and (device_id is None or m.device_id == device_id)]

    def devices(self, system: str | None = None):
        if self.store is not None:
            return self.store.devices(system)
        counts = {}
        for item in self.snapshot(system=system):
            key = (item.system, item.device_id)
            counts[key] = counts.get(key, 0) + 1
        return [{"system": k[0], "device_id": k[1], "message_count": v}
                for k, v in sorted(counts.items())]

    def latest_readings(self, system: str, device_id: str | None = None):
        messages = self.snapshot(system=system, device_id=device_id)
        if not messages:
            return None, []
        sensor_type = messages[-1].sensor_type
        latest = {}
        for item in messages:
            if item.sensor_type == sensor_type:
                latest[item.reading.layer] = item.reading
        return sensor_type, list(latest.values())

    def stats(self):
        with self._lock:
            result = {
                "buffered_count": len(self._messages), "capacity": self.capacity,
                "accepted_count": self.accepted_count,
                "duplicate_count": self.duplicate_count,
                "malformed_count": self.malformed_count,
            }
        if self.store is not None:
            result["persistent_count"] = self.store.count()
        return result
