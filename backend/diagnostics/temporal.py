from datetime import datetime, timezone
from typing import Optional

from diagnostics.correlation import find_path

MAX_TELEMETRY_AGE_SECONDS = 5


def _normalise_timestamp(value):
    if value is None:
        return None, "missing"
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc), "assumed_utc"
    return value.astimezone(timezone.utc), "valid"


def analyze_temporal_order(
    current_telemetry,
    graph: Optional[dict] = None,
    historical_snapshots: Optional[list] = None,
    now: Optional[datetime] = None
) -> dict:
    """
    Analyse timestamped snapshots in chronological order.

    Historical fault onset means the earliest supplied snapshot in which
    a component reports a non-ok status. It is not proof of physical onset.
    """
    reference_time = now or datetime.now(timezone.utc)
    reference_time, _ = _normalise_timestamp(reference_time)

    snapshots = list(historical_snapshots or [])
    if current_telemetry is not None:
        snapshots.append(current_telemetry)

    observations = []
    timestamp_issues = []
    component_events = []

    for snapshot_index, snapshot in enumerate(snapshots):
        for reading in snapshot.readings:
            timestamp, timestamp_state = _normalise_timestamp(reading.timestamp)

            if timestamp is None:
                timestamp_issues.append({
                    "snapshot_index": snapshot_index,
                    "component": reading.layer,
                    "issue": "missing_timestamp"
                })
                continue

            age_seconds = (reference_time - timestamp).total_seconds()
            observation = {
                "snapshot_index": snapshot_index,
                "component": reading.layer,
                "timestamp": timestamp.isoformat(),
                "status": reading.status,
                "value": reading.value,
                "unit": reading.unit,
                "age_seconds": round(age_seconds, 3),
                "timestamp_state": timestamp_state
            }
            observations.append(observation)

            if age_seconds < 0:
                timestamp_issues.append({
                    "snapshot_index": snapshot_index,
                    "component": reading.layer,
                    "issue": "future_timestamp",
                    "timestamp": timestamp.isoformat()
                })

            if reading.status != "ok":
                component_events.append({
                    **observation,
                    "anomaly_type": "component_error"
                })

    observations.sort(key=lambda item: (item["timestamp"], item["snapshot_index"]))
    component_events.sort(key=lambda item: (item["timestamp"], item["snapshot_index"]))

    # Determine first observed status failure for each component across history.
    first_fault_by_component = {}
    for event in component_events:
        first_fault_by_component.setdefault(event["component"], event)

    # Staleness applies to the latest/current snapshot, not historical snapshots.
    stale_events = []
    if current_telemetry is not None:
        for reading in current_telemetry.readings:
            timestamp, _ = _normalise_timestamp(reading.timestamp)
            if timestamp is None:
                continue
            age_seconds = (reference_time - timestamp).total_seconds()
            if 0 <= age_seconds > MAX_TELEMETRY_AGE_SECONDS:
                stale_events.append({
                    "component": reading.layer,
                    "anomaly_type": "stale_telemetry",
                    "timestamp": timestamp.isoformat(),
                    "age_seconds": round(age_seconds, 3)
                })

    # Compare each component's first observed status failure.
    temporal_relationships = []
    candidates = list(first_fault_by_component.values())
    for i, earlier in enumerate(candidates):
        for later in candidates[i + 1:]:
            earlier_time = datetime.fromisoformat(earlier["timestamp"])
            later_time = datetime.fromisoformat(later["timestamp"])
            earlier_component = earlier["component"]
            later_component = later["component"]

            if earlier_component == later_component or later_time <= earlier_time:
                continue

            path = find_path(graph or {}, earlier_component, later_component)
            if path:
                temporal_relationships.append({
                    "earlier_component": earlier_component,
                    "later_component": later_component,
                    "earlier_anomaly": earlier["anomaly_type"],
                    "later_anomaly": later["anomaly_type"],
                    "time_difference_seconds": round(
                        (later_time - earlier_time).total_seconds(), 3
                    ),
                    "dependency_path": path,
                    "relationship": "temporal_dependency_candidate",
                    "causation_confirmed": False
                })

    first_observed_anomaly = (
        min(component_events, key=lambda item: item["timestamp"])
        if component_events else None
    )

    return {
        "snapshot_count": len(snapshots),
        "observation_count": len(observations),
        "timeline": observations,
        "component_error_count": len(component_events),
        "component_errors": component_events,
        "first_fault_by_component": first_fault_by_component,
        "first_observed_anomaly": first_observed_anomaly,
        "stale_telemetry": stale_events,
        "timestamp_issues": timestamp_issues,
        "temporal_relationship_count": len(temporal_relationships),
        "temporal_relationships": temporal_relationships,
        "limitations": [
            "Fault onset is the first supplied observation of an error, not necessarily the physical onset.",
            "Temporal order and a dependency path do not prove causation.",
            "Clock skew between components can distort event ordering.",
            "No historical onset can be inferred for events absent from supplied snapshots."
        ]
    }
