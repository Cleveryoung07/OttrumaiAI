from datetime import datetime, timedelta, timezone

from models.system import SystemDefinition
from models.telemetry import Reading, TelemetryData


class SystemSimulator:

    def __init__(self):
        self.system = SystemDefinition(
            system="OttrumaiAI Simulated Temperature System",
            components=[
                {"id": "sensor", "type": "sensor", "telemetry_expected": True},
                {"id": "esp32", "type": "microcontroller", "telemetry_expected": True},
                {"id": "mqtt", "type": "message_broker", "telemetry_expected": True},
                {"id": "api", "type": "backend", "telemetry_expected": True},
                {"id": "database", "type": "database", "telemetry_expected": True},
                {"id": "frontend", "type": "frontend", "telemetry_expected": True}
            ],
            connections=[
                {"source": "sensor", "target": "esp32"},
                {"source": "esp32", "target": "mqtt"},
                {"source": "mqtt", "target": "api"},
                {"source": "api", "target": "database"},
                {"source": "database", "target": "frontend"}
            ]
        )

    def generate_telemetry(self, temperature=84.7, timestamp=None, statuses=None):
        timestamp = timestamp or datetime.now(timezone.utc)
        statuses = statuses or {}
        layers = ["sensor", "esp32", "mqtt", "api", "database", "frontend"]

        readings = [
            Reading(
                layer=layer,
                value=temperature,
                unit="C",
                status=statuses.get(layer, "ok"),
                timestamp=timestamp
            )
            for layer in layers
        ]

        return TelemetryData(
            system="OttrumaiAI Simulated Temperature System",
            sensor_type="temperature",
            readings=readings
        )

    def generate_historical_scenario(self):
        """Return four ordered snapshots with progressively observed errors."""
        start = datetime.now(timezone.utc) - timedelta(seconds=4)
        stages = [
            {},
            {"sensor": "error"},
            {"sensor": "error", "esp32": "error"},
            {"sensor": "error", "esp32": "error", "mqtt": "error"}
        ]
        return [
            self.generate_telemetry(
                timestamp=start + timedelta(seconds=index),
                statuses=statuses
            )
            for index, statuses in enumerate(stages)
        ]


if __name__ == "__main__":
    simulator = SystemSimulator()
    print("OTTRUMAI AI - SYSTEM SIMULATOR")
    print("--------------------------------")
    print("\nSystem Graph:")
    print(simulator.system)
    telemetry = simulator.generate_telemetry()
    print("\nGenerated Telemetry:")
    for reading in telemetry.readings:
        print(
            f"{reading.layer}: {reading.value} {reading.unit} "
            f"| Status: {reading.status} | Timestamp: {reading.timestamp}"
        )
