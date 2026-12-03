from datetime import datetime, timedelta, timezone

from models.telemetry import TelemetryData


class FaultInjector:

    @staticmethod
    def inject_api_scaling_error(
        telemetry: TelemetryData,
        multiplier: float = 10.0
    ) -> TelemetryData:

        faulty_readings = []
        downstream_layers = {"api", "database", "frontend"}

        for reading in telemetry.readings:

            if reading.layer in downstream_layers:
                faulty_reading = reading.model_copy(
                    update={
                        "value": reading.value * multiplier
                        if reading.value is not None
                        else None
                    }
                )
                faulty_readings.append(faulty_reading)

            else:
                faulty_readings.append(reading.model_copy())

        return telemetry.model_copy(
            update={"readings": faulty_readings}
        )

    @staticmethod
    def inject_sensor_failure(
        telemetry: TelemetryData
    ) -> TelemetryData:

        faulty_readings = []

        for reading in telemetry.readings:

            if reading.layer == "sensor":
                faulty_reading = reading.model_copy(
                    update={"status": "error"}
                )
                faulty_readings.append(faulty_reading)

            else:
                faulty_readings.append(reading.model_copy())

        return telemetry.model_copy(
            update={"readings": faulty_readings}
        )

    @staticmethod
    def inject_unit_mismatch(
        telemetry: TelemetryData
    ) -> TelemetryData:

        faulty_readings = []
        downstream_layers = {"api", "database", "frontend"}

        for reading in telemetry.readings:

            if reading.layer in downstream_layers:
                faulty_reading = reading.model_copy(
                    update={"unit": "F"}
                )
                faulty_readings.append(faulty_reading)

            else:
                faulty_readings.append(reading.model_copy())

        return telemetry.model_copy(
            update={"readings": faulty_readings}
        )

    @staticmethod
    def inject_missing_telemetry(
        telemetry: TelemetryData
    ) -> TelemetryData:

        faulty_readings = []

        for reading in telemetry.readings:

            if reading.layer != "api":
                faulty_readings.append(reading.model_copy())

        return telemetry.model_copy(
            update={"readings": faulty_readings}
        )

    @staticmethod
    def inject_stale_telemetry(
        telemetry: TelemetryData,
        age_seconds: int = 15
    ) -> TelemetryData:

        faulty_readings = []

        stale_timestamp = (
            datetime.now(timezone.utc)
            - timedelta(seconds=age_seconds)
        )

        for reading in telemetry.readings:

            if reading.layer == "api":
                faulty_reading = reading.model_copy(
                    update={"timestamp": stale_timestamp}
                )
                faulty_readings.append(faulty_reading)

            else:
                faulty_readings.append(reading.model_copy())

        return telemetry.model_copy(
            update={"readings": faulty_readings}
        )
    @staticmethod
    def inject_multiple_faults(
        telemetry: TelemetryData
    ) -> TelemetryData:

        from datetime import datetime, timedelta, timezone

        faulty_readings = []

        stale_timestamp = (
            datetime.now(timezone.utc) - timedelta(seconds=15)
        )

        for reading in telemetry.readings:

            updates = {}

            # Fault 1: Sensor failure
            if reading.layer == "sensor":
                updates["status"] = "error"

            # Fault 2: API stale telemetry
            elif reading.layer == "api":
                updates["timestamp"] = stale_timestamp

            # Fault 3: Database value corruption
            elif reading.layer in {"database", "frontend"}:
                updates["value"] = (
                    reading.value * 10
                    if reading.value is not None
                    else None
                )

            faulty_readings.append(
                reading.model_copy(update=updates)
            )

        return telemetry.model_copy(
            update={"readings": faulty_readings}
        )