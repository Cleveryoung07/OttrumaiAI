from datetime import datetime, timedelta, timezone

from models.telemetry import Reading, TelemetryData
from diagnostics.temporal import analyze_temporal_order


def test_temporal_analysis():

    now = datetime.now(timezone.utc)

    telemetry = TelemetryData(
        system="OttrumaiAI_Test",
        sensor_type="temperature",
        readings=[
            Reading(
                layer="sensor",
                value=84.7,
                unit="C",
                timestamp=now - timedelta(seconds=2),
                status="ok"
            ),
            Reading(
                layer="esp32",
                value=84.7,
                unit="C",
                timestamp=now - timedelta(seconds=4),
                status="ok"
            ),
            Reading(
                layer="mqtt",
                value=84.7,
                unit="C",
                timestamp=now - timedelta(seconds=8),
                status="ok"
            ),
            Reading(
                layer="api",
                value=847.0,
                unit="C",
                timestamp=now - timedelta(seconds=12),
                status="error"
            )
        ]
    )

    result = analyze_temporal_order(telemetry)

    print("\n===== TEMPORAL ANALYSIS TEST =====")

    print("Observations:", result["observation_count"])
    print("Anomalies:", result["anomaly_count"])

    print("\nTimeline:")

    for observation in result["timeline"]:
        print(
            observation["layer"],
            "|",
            observation["timestamp"],
            "| Age:",
            observation["age_seconds"]
        )

    print("\nDetected Anomalies:")

    for anomaly in result["anomalies"]:
        print(
            anomaly["layer"],
            "|",
            anomaly["anomaly_type"]
        )

    print("\nFirst Observed Anomaly:")

    print(result["first_observed_anomaly"])


if __name__ == "__main__":
    test_temporal_analysis()