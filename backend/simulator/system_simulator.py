from datetime import datetime, timezone

from models.system import SystemDefinition
from models.telemetry import Reading, TelemetryData


class SystemSimulator:

    def __init__(self):

        self.system = SystemDefinition(
            system="OttrumaiAI Simulated Temperature System",

            components=[
                {"id": "sensor", "type": "sensor"},
                {"id": "esp32", "type": "microcontroller"},
                {"id": "mqtt", "type": "message_broker"},
                {"id": "api", "type": "backend"},
                {"id": "database", "type": "database"},
                {"id": "frontend", "type": "frontend"}
            ],

            connections=[
                {"source": "sensor", "target": "esp32"},
                {"source": "esp32", "target": "mqtt"},
                {"source": "mqtt", "target": "api"},
                {"source": "api", "target": "database"},
                {"source": "database", "target": "frontend"}
            ]
        )

    def generate_telemetry(self, temperature=84.7):

        # Record when this observation cycle was generated
        timestamp = datetime.now(timezone.utc)

        layers = [
            "sensor",
            "esp32",
            "mqtt",
            "api",
            "database",
            "frontend"
        ]

        readings = []

        for layer in layers:

            readings.append(
                Reading(
                    layer=layer,
                    value=temperature,
                    unit="C",
                    status="ok",
                    timestamp=timestamp
                )
            )

        return TelemetryData(
            system="OttrumaiAI Simulated Temperature System",
            sensor_type="temperature",
            readings=readings
        )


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
            f"{reading.layer}: "
            f"{reading.value} {reading.unit} "
            f"| Status: {reading.status} "
            f"| Timestamp: {reading.timestamp}"
        )