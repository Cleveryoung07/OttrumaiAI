from models.telemetry import TelemetryData


class FaultInjector:

    @staticmethod
    def inject_api_scaling_error(
        telemetry: TelemetryData,
        multiplier: float = 10.0
    ) -> TelemetryData:

        faulty_readings = []

        downstream_layers = {
            "api",
            "database",
            "frontend"
        }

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