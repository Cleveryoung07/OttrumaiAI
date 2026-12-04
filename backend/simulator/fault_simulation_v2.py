from datetime import datetime, timedelta, timezone

from models.telemetry import Reading, TelemetryData
from simulator.system_simulator import SystemSimulator


class FaultSimulationV2:
    """Deterministic fault scenarios for the simulated IoT pipeline."""

    def __init__(self):
        self.simulator = SystemSimulator()

    def healthy(self, timestamp=None):
        return self.simulator.generate_telemetry(timestamp=timestamp)

    @staticmethod
    def packet_loss(telemetry, component="mqtt"):
        """Represent a dropped component message by omitting its reading."""
        readings = [
            reading.model_copy()
            for reading in telemetry.readings
            if reading.layer != component
        ]
        return telemetry.model_copy(update={"readings": readings})

    @staticmethod
    def delayed_reading(telemetry, component="api", delay_seconds=15):
        """Represent delayed delivery using an older observation timestamp."""
        delayed_at = datetime.now(timezone.utc) - timedelta(seconds=delay_seconds)
        readings = [
            reading.model_copy(
                update={"timestamp": delayed_at}
            ) if reading.layer == component else reading.model_copy()
            for reading in telemetry.readings
        ]
        return telemetry.model_copy(update={"readings": readings})

    @staticmethod
    def corrupted_value(telemetry, component="database", multiplier=10.0):
        """Corrupt one layer's reported value without mutating the input."""
        readings = []
        for reading in telemetry.readings:
            if reading.layer == component and reading.value is not None:
                readings.append(reading.model_copy(
                    update={"value": reading.value * multiplier}
                ))
            else:
                readings.append(reading.model_copy())
        return telemetry.model_copy(update={"readings": readings})

    @staticmethod
    def independent_failures(telemetry, components=("sensor", "database")):
        """Mark separate components as failed in the same observation."""
        failed = set(components)
        readings = [
            reading.model_copy(
                update={"status": "error"}
            ) if reading.layer in failed else reading.model_copy()
            for reading in telemetry.readings
        ]
        return telemetry.model_copy(update={"readings": readings})

    def recovery_sequence(self, start=None):
        """Generate a four-snapshot history with failure then recovery events."""
        start = start or (
            datetime.now(timezone.utc) - timedelta(seconds=4)
        )
        stages = [
            {},
            {"sensor": "error"},
            {"sensor": "ok", "database": "error"},
            {"sensor": "ok", "database": "ok"}
        ]
        return [
            self.simulator.generate_telemetry(
                timestamp=start + timedelta(seconds=index),
                statuses=statuses
            )
            for index, statuses in enumerate(stages)
        ]

    def build_scenarios(self):
        baseline = self.healthy()
        return {
            "healthy": baseline,
            "mqtt_packet_loss": self.packet_loss(baseline, "mqtt"),
            "api_delivery_delay": self.delayed_reading(baseline, "api", 15),
            "database_value_corruption": self.corrupted_value(
                baseline, "database", 10.0
            ),
            "independent_component_failures": self.independent_failures(
                baseline, ("sensor", "database")
            ),
            "recovery_history": self.recovery_sequence()
        }


def evaluate_simulation_v2():
    from diagnostics.engine import diagnose

    simulator = FaultSimulationV2()
    scenarios = simulator.build_scenarios()
    system = simulator.simulator.system
    results = {}

    for name, telemetry in scenarios.items():
        if name == "recovery_history":
            history = telemetry
            report = diagnose(
                history[-1].readings,
                system,
                historical_snapshots=history[:-1]
            )
            temporal = report.get("temporal_analysis", {})
            results[name] = {
                "status": report["status"],
                "historical_component_errors": [
                    event["component"]
                    for event in temporal.get("component_errors", [])
                ],
                "snapshot_count": temporal.get("snapshot_count", 0)
            }
        else:
            report = diagnose(telemetry.readings, system)
            results[name] = {
                "status": report["status"],
                "fault_types": sorted({
                    fault["fault_type"]
                    for fault in report.get("faults", [])
                }),
                "fault_layers": sorted({
                    fault.get("fault_layer")
                    for fault in report.get("faults", [])
                    if fault.get("fault_layer")
                })
            }

    return results


if __name__ == "__main__":
    print("===== OTTRUMAI AI: FAULT SIMULATION V2 =====")
    for scenario, result in evaluate_simulation_v2().items():
        print(f"\n{scenario}:")
        for key, value in result.items():
            print(f"  {key}: {value}")
