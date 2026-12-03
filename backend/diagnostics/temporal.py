from datetime import datetime, timezone

from diagnostics.correlation import find_path


MAX_TELEMETRY_AGE_SECONDS = 5


def analyze_temporal_order(telemetry, graph=None) -> dict:

    observations = []
    anomalies = []
    relationships = []

    current_time = datetime.now(timezone.utc)

    # STEP 1: Collect telemetry observations
    for reading in telemetry.readings:

        if reading.timestamp is None:
            continue

        timestamp = reading.timestamp

        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)

        age_seconds = (
            current_time - timestamp
        ).total_seconds()

        observation = {
            "layer": reading.layer,
            "timestamp": timestamp,
            "status": reading.status,
            "value": reading.value,
            "age_seconds": round(age_seconds, 2)
        }

        observations.append(observation)

        # STEP 2: Detect component errors
        if reading.status != "ok":

            anomalies.append({
                **observation,
                "anomaly_type": "component_error"
            })

        # STEP 3: Detect stale telemetry
        if age_seconds > MAX_TELEMETRY_AGE_SECONDS:

            anomalies.append({
                **observation,
                "anomaly_type": "stale_telemetry"
            })

    # STEP 4: Sort observations and anomalies
    observations.sort(
        key=lambda item: item["timestamp"]
    )

    anomalies.sort(
        key=lambda item: item["timestamp"]
    )

    # STEP 5: Compare anomaly pairs
    for i in range(len(anomalies)):

        for j in range(i + 1, len(anomalies)):

            first = anomalies[i]
            second = anomalies[j]

            first_layer = first["layer"]
            second_layer = second["layer"]

            if first_layer == second_layer:
                continue

            time_difference = (
                second["timestamp"] - first["timestamp"]
            ).total_seconds()

            path = None

            if graph:
                path = find_path(
                    graph,
                    first_layer,
                    second_layer
                )

            if time_difference >= 0 and path:

                relationships.append({
                    "earlier_component": first_layer,
                    "later_component": second_layer,
                    "earlier_anomaly": first["anomaly_type"],
                    "later_anomaly": second["anomaly_type"],
                    "time_difference_seconds": round(
                        time_difference, 2
                    ),
                    "dependency_path": path,
                    "relationship": "temporal_dependency_candidate",
                    "causation_confirmed": False
                })

    # STEP 6: Identify earliest observed anomaly
    first_anomaly = anomalies[0] if anomalies else None

    return {
        "observation_count": len(observations),
        "timeline": observations,
        "anomaly_count": len(anomalies),
        "anomalies": anomalies,
        "first_observed_anomaly": first_anomaly,
        "temporal_relationship_count": len(relationships),
        "temporal_relationships": relationships,
        "limitations": [
            "The earliest observed anomaly is not necessarily "
            "the root cause.",
            "Temporal ordering does not establish causation.",
            "Clock differences between components can affect "
            "temporal ordering.",
            "Repeated anomaly observations may be needed to "
            "establish reliable fault progression."
        ]
    }