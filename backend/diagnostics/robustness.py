from datetime import datetime, timezone
from math import isfinite


DEFAULT_MAX_CLOCK_SKEW_SECONDS = 5.0


def analyze_telemetry_quality(
    readings,
    system,
    now=None,
    max_clock_skew_seconds=DEFAULT_MAX_CLOCK_SKEW_SECONDS
):
    """
    Inspect telemetry quality before diagnosis.

    Missing readings are evaluated only for components explicitly configured
    with telemetry_expected=True. Infrastructure and presentation components
    are not assumed to emit telemetry merely because they exist in the graph.
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")

    findings = []
    by_layer = {}

    for index, reading in enumerate(readings):
        by_layer.setdefault(reading.layer, []).append((index, reading))

        if reading.timestamp is None:
            findings.append({
                "type": "missing_timestamp",
                "severity": "medium",
                "component": reading.layer,
                "reading_index": index,
                "message": "Reading has no timestamp; freshness cannot be evaluated."
            })
        elif reading.timestamp.tzinfo is None:
            findings.append({
                "type": "naive_timestamp",
                "severity": "medium",
                "component": reading.layer,
                "reading_index": index,
                "message": "Timestamp has no timezone; its clock basis is ambiguous."
            })
        else:
            age = (now - reading.timestamp.astimezone(timezone.utc)).total_seconds()
            if age < 0:
                findings.append({
                    "type": "future_timestamp",
                    "severity": "medium",
                    "component": reading.layer,
                    "reading_index": index,
                    "age_seconds": round(age, 3),
                    "message": "Reading timestamp is ahead of the evaluation clock."
                })

        if reading.value is not None and not isfinite(reading.value):
            findings.append({
                "type": "non_finite_value",
                "severity": "high",
                "component": reading.layer,
                "reading_index": index,
                "message": "Reading value is NaN or infinite and is unsuitable for numeric comparison."
            })

    expected = {
        component.id for component in system.components
        if component.telemetry_expected
    }
    received = set(by_layer)

    for component in sorted(expected - received):
        findings.append({
            "type": "missing_component",
            "severity": "high",
            "component": component,
            "message": "No reading was supplied for a component configured to emit telemetry."
        })

    for component, entries in by_layer.items():
        if len(entries) > 1:
            values = {entry.value for _, entry in entries}
            findings.append({
                "type": "duplicate_component_reading",
                "severity": "high" if len(values) > 1 else "medium",
                "component": component,
                "reading_indices": [index for index, _ in entries],
                "conflicting_values": len(values) > 1,
                "message": (
                    "Multiple readings were supplied for the same component."
                    if len(values) == 1 else
                    "Multiple readings for this component contain conflicting values."
                )
            })

    # Clock skew is assessed only when at least two timezone-aware timestamps exist.
    aware_times = [
        (reading.layer, reading.timestamp.astimezone(timezone.utc))
        for reading in readings
        if reading.timestamp is not None and reading.timestamp.tzinfo is not None
    ]
    if len(aware_times) > 1:
        times = [timestamp for _, timestamp in aware_times]
        skew = (max(times) - min(times)).total_seconds()
        if skew > max_clock_skew_seconds:
            findings.append({
                "type": "clock_skew",
                "severity": "medium",
                "components": sorted({layer for layer, _ in aware_times}),
                "observed_skew_seconds": round(skew, 3),
                "threshold_seconds": max_clock_skew_seconds,
                "message": "Component timestamps differ beyond the configured clock-skew threshold."
            })

    # Unit consistency is checked along declared system connections.
    unique_readings = {
        layer: entries[0][1]
        for layer, entries in by_layer.items()
        if len(entries) == 1
    }
    for connection in system.connections:
        source = unique_readings.get(connection.source)
        target = unique_readings.get(connection.target)
        if source is None or target is None:
            continue
        if source.unit != target.unit:
            findings.append({
                "type": "unit_inconsistency",
                "severity": "high",
                "source_component": connection.source,
                "target_component": connection.target,
                "source_unit": source.unit,
                "target_unit": target.unit,
                "message": "Connected components report different units; value comparison may be invalid."
            })

    high_count = sum(item["severity"] == "high" for item in findings)
    medium_count = sum(item["severity"] == "medium" for item in findings)
    return {
        "status": "quality_issues_detected" if findings else "clean",
        "finding_count": len(findings),
        "high_severity_count": high_count,
        "medium_severity_count": medium_count,
        "findings": findings,
        "limitations": [
            "Missing telemetry is checked only for components explicitly marked telemetry_expected.",
            "Quality findings describe the supplied data, not the physical health of a component.",
            "Clock skew is estimated from timestamps and cannot identify which clock is incorrect.",
            "Different units may be valid if an intentional conversion occurs between components.",
            "Duplicate readings are reported without choosing which reading is authoritative.",
            "This analyzer does not modify or discard telemetry."
        ]
    }
