from datetime import datetime, timezone
from typing import Dict, List
from diagnostics.severity import prioritize_faults
from models.system import SystemDefinition
from models.telemetry import Reading, TelemetryData
from diagnostics.temporal import analyze_temporal_order
from models.evidence import EvidenceItem, DiagnosticEvidence
from diagnostics.correlation import correlate_faults
from diagnostics.rca import analyze_root_cause
from diagnostics.propagation import analyze_fault_propagation
from diagnostics.localization import localize_faults


MAX_TELEMETRY_AGE_SECONDS = 5

def create_evidence(
    fault_type: str,
    message: str,
    evidence_items: List[EvidenceItem],
    source_layer: str = None,
    target_layer: str = None,
    expected_value: float = None,
    observed_value: float = None,
    unit: str = None,
    limitations: List[str] = None
) -> dict:

    diagnostic = DiagnosticEvidence(
        fault_type=fault_type,
        source_layer=source_layer,
        target_layer=target_layer,
        expected_value=expected_value,
        observed_value=observed_value,
        unit=unit,
        confidence=0.0,
        evidence=evidence_items,
        explanation=message,
        limitations=limitations or [
            "The detected anomaly does not independently establish its root cause."
        ]
    )

    return diagnostic.model_dump(mode="json")


def diagnose(readings: List[Reading], system: SystemDefinition, historical_snapshots=None) -> dict:

    reading_map: Dict[str, Reading] = {
        reading.layer: reading for reading in readings
    }

    faults = []

    # STEP 1: Find missing telemetry

    missing_components = [
        component.id
        for component in system.components
        if component.telemetry_expected and component.id not in reading_map
    ]

    for component in missing_components:
        message = f"Telemetry missing from {component}."

        evidence_data = create_evidence(
            fault_type="missing_telemetry",
            message=message,
            evidence_items=[
                EvidenceItem(
                    layer=component,
                    status="missing",
                    description="No telemetry reading was received for this component."
                )
            ],
            limitations=[
                "Missing telemetry does not establish whether the component, "
                "network, or telemetry pipeline caused the absence."
            ]
        )

        faults.append({
            "fault_type": "missing_telemetry",
            "fault_layer": component,
            "evidence": evidence_data,
            "message": message
        })

    # STEP 2: Check timestamps

    current_time = datetime.now(timezone.utc)

    for component in system.components:

        if component.id not in reading_map:
            continue

        reading = reading_map[component.id]

        if reading.timestamp is None:
            faults.append({
                "fault_type": "missing_timestamp",
                "fault_layer": reading.layer,
                "message": f"Timestamp missing from {reading.layer}."
            })
            continue

        if reading.timestamp.tzinfo is None:
            faults.append({
                "fault_type": "invalid_timestamp",
                "fault_layer": reading.layer,
                "message": f"Invalid timestamp from {reading.layer}."
            })
            continue

        age_seconds = (
            current_time - reading.timestamp
        ).total_seconds()

        if age_seconds < 0:
            faults.append({
                "fault_type": "future_timestamp",
                "fault_layer": reading.layer,
                "message": f"Timestamp from {reading.layer} is in the future."
            })

        elif age_seconds > MAX_TELEMETRY_AGE_SECONDS:
            message = f"Telemetry from {reading.layer} is stale."
            evidence_data = create_evidence(
                fault_type="stale_telemetry",
                message=message,
                evidence_items=[
                    EvidenceItem(
                        layer=reading.layer,
                        value=reading.value,
                        unit=reading.unit,
                        status=reading.status,
                        observed_at=reading.timestamp,
                        description=(
                            f"Reading is {round(age_seconds, 2)} seconds old."
                        )
                    )
                ],
                limitations=[
                    "Stale telemetry indicates delayed data, but does not "
                    "establish whether the delay originated in the component, "
                    "network, or processing pipeline."
                ]
            )
            faults.append({
                "fault_type": "stale_telemetry",
                "fault_layer": reading.layer,
                "age_seconds": round(age_seconds, 2),
                "evidence": evidence_data,
                "message": message
            })

    # STEP 3: Check component statuses

    for component in system.components:

        if component.id not in reading_map:
            continue

        reading = reading_map[component.id]

        if reading.status != "ok":

            message = (
                f"Telemetry from {reading.layer} "
                f"is marked as {reading.status}."
            )

            evidence_data = create_evidence(
                fault_type="telemetry_failure",
                message=message,
                evidence_items=[
                    EvidenceItem(
                        layer=reading.layer,
                        value=reading.value,
                        unit=reading.unit,
                        status=reading.status,
                        observed_at=reading.timestamp,
                        description=(
                            f"Component reported status: {reading.status}."
                        )
                    )
                ],
                limitations=[
                    "A reported failure status indicates a component-level "
                    "problem, but the underlying physical cause is not established."
                ]
            )

            faults.append({
                "fault_type": "telemetry_failure",
                "fault_layer": reading.layer,
                "evidence": evidence_data,
                "message": message
            })

    # STEP 4: Compare connected components

    for connection in system.connections:

        if (
            connection.source not in reading_map
            or connection.target not in reading_map
        ):
            continue

        source = reading_map[connection.source]
        target = reading_map[connection.target]

        # Cannot reliably compare values with missing timestamps
        # or invalid timestamps.
        if (
            source.timestamp is None
            or target.timestamp is None
            or source.timestamp.tzinfo is None
            or target.timestamp.tzinfo is None
        ):
            continue

        if source.unit != target.unit:

            message = (
                f"Unit changed from {source.unit} to "
                f"{target.unit} between {source.layer} "
                f"and {target.layer}."
            )

            evidence_data = create_evidence(
                fault_type="unit_mismatch",
                message=message,
                evidence_items=[
                    EvidenceItem(
                        layer=source.layer,
                        value=source.value,
                        unit=source.unit,
                        status=source.status,
                        observed_at=source.timestamp,
                        description="Unit reported by the source component."
                    ),
                    EvidenceItem(
                        layer=target.layer,
                        value=target.value,
                        unit=target.unit,
                        status=target.status,
                        observed_at=target.timestamp,
                        description="Unit reported by the target component."
                    )
                ],
                source_layer=source.layer,
                target_layer=target.layer,
                expected_value=source.value,
                observed_value=target.value,
                unit=target.unit,
                limitations=[
                    "Different units indicate a mismatch, but do not establish "
                    "whether a valid conversion was intended or performed."
                ]
            )

            faults.append({
                "fault_type": "unit_mismatch",
                "source_layer": source.layer,
                "target_layer": target.layer,
                "fault_layer": target.layer,
                "source_unit": source.unit,
                "target_unit": target.unit,
                "evidence": evidence_data,
                "message": message
            })

            continue

        if source.value is None or target.value is None:
            continue

        if source.value != target.value:

            message = (
                f"Value changed from {source.value} at "
                f"{source.layer} to {target.value} at "
                f"{target.layer}."
            )

            evidence = [
                EvidenceItem(
                    layer=source.layer,
                    value=source.value,
                    unit=source.unit,
                    status=source.status,
                    observed_at=source.timestamp,
                    description="Value observed at the source layer."
                ),
                EvidenceItem(
                    layer=target.layer,
                    value=target.value,
                    unit=target.unit,
                    status=target.status,
                    observed_at=target.timestamp,
                    description="Value observed at the target layer."
                )
            ]

            evidence_data = create_evidence(
                fault_type="value_divergence",
                message=message,
                evidence_items=evidence,
                source_layer=source.layer,
                target_layer=target.layer,
                expected_value=source.value,
                observed_value=target.value,
                unit=target.unit,
                limitations=[
                    "A value difference identifies a divergence, "
                    "but does not prove its root cause."
                ]
            )

            faults.append({
                "fault_type": "value_divergence",
                "fault_layer": target.layer,
                "source_layer": source.layer,
                "target_layer": target.layer,
                "evidence": evidence_data,
                "message": message
            })

    # STEP 5: Generate the final report
    faults = prioritize_faults(faults)
    graph = {
        component.id: []
        for component in system.components
    }
    for connection in system.connections:
        graph[connection.source].append(connection.target)
    correlations = correlate_faults(faults, graph)
    rca_report = analyze_root_cause(faults, graph)
    propagation_report = analyze_fault_propagation(
    faults,
    graph
)
    current_telemetry = TelemetryData(
        system=system.system,
        sensor_type="unknown",
        readings=readings
    )
    temporal_report = analyze_temporal_order(
        current_telemetry,
        graph=graph,
        historical_snapshots=historical_snapshots
    )
    localization_report = localize_faults(faults, graph, temporal_report)
    
    if not faults:
        return {
            "status": "healthy",
            "fault_count": 0,
            "faults": [],
            "temporal_analysis": temporal_report,
            "cross_layer_localization": localization_report,
            "message": "No obvious faults detected."
        }

    if len(faults) == 1:
        return {
            "status": (
                "insufficient_data"
                if faults[0]["fault_type"] in {
                    "missing_telemetry",
                    "missing_timestamp",
                    "invalid_timestamp"
                }
                else "fault_detected"
            ),
            "fault_count": 1,
            **faults[0],
            "faults": faults,
            "root_cause_analysis": rca_report,
            "propagation_analysis": propagation_report,
            "temporal_analysis": temporal_report,
            "cross_layer_localization": localization_report
        }

    return {
        "status": "multiple_faults",
        "fault_count": len(faults),
        "faults": faults,
        "correlations": correlations,
        "root_cause_analysis": rca_report,
        "propagation_analysis": propagation_report,
        "temporal_analysis": temporal_report,
        "cross_layer_localization": localization_report,
        "message": (
            f"OttrumaiAI detected {len(faults)} anomalies."
        ),
        "limitations": [
            "Multiple detected anomalies do not necessarily represent "
            "independent root causes.",
            "Root-cause relationships have not yet been established."
        ]
    }
