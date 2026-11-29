from typing import Dict, List

from models.system import SystemDefinition
from models.telemetry import Reading
from models.evidence import EvidenceItem, DiagnosticEvidence


def diagnose(readings: List[Reading], system: SystemDefinition) -> dict:
    reading_map: Dict[str, Reading] = {
        reading.layer: reading for reading in readings
    }

    # 1. Check whether telemetry exists for every component.
    missing_components = [
        component.id
        for component in system.components
        if component.id not in reading_map
    ]

    if missing_components:
        return {
            "status": "insufficient_data",
            "fault_type": "missing_telemetry",
            "missing_components": missing_components,
            "message": (
                "Telemetry is missing for one or more components "
                "in the system graph."
            ),
            "limitations": [
                "A complete diagnosis is not possible without telemetry "
                "from every defined component."
            ],
        }

    # 2. Check every connection in the system graph.
    for connection in system.connections:
        source = reading_map[connection.source]
        target = reading_map[connection.target]

        # Record the observations for this connection.
        evidence_items = [
            EvidenceItem(
                layer=source.layer,
                value=source.value,
                unit=source.unit,
                status=source.status,
                description=f"Observation from {source.layer}.",
            ),
            EvidenceItem(
                layer=target.layer,
                value=target.value,
                unit=target.unit,
                status=target.status,
                description=f"Observation from {target.layer}.",
            ),
        ]

        # Check source telemetry status.
        if source.status != "ok":
            return {
                "status": "fault_detected",
                "fault_layer": source.layer,
                "fault_type": "telemetry_failure",
                "message": (
                    f"Telemetry from {source.layer} is marked "
                    f"as {source.status}."
                ),
                "evidence": [
                    item.model_dump(mode="json")
                    for item in evidence_items
                ],
                "limitations": [
                    "The reported status indicates a problem, but its "
                    "underlying cause has not yet been established."
                ],
            }

        # Check target telemetry status.
        if target.status != "ok":
            return {
                "status": "fault_detected",
                "fault_layer": target.layer,
                "fault_type": "telemetry_failure",
                "message": (
                    f"Telemetry from {target.layer} is marked "
                    f"as {target.status}."
                ),
                "evidence": [
                    item.model_dump(mode="json")
                    for item in evidence_items
                ],
                "limitations": [
                    "The reported status indicates a problem, but its "
                    "underlying cause has not yet been established."
                ],
            }

        # A missing value cannot be compared.
        if source.value is None or target.value is None:
            continue

        # Units must match before comparing numeric values.
        if source.unit != target.unit:
            return {
                "status": "fault_detected",
                "fault_layer": target.layer,
                "fault_type": "unit_mismatch",
                "source_layer": source.layer,
                "target_layer": target.layer,
                "source_unit": source.unit,
                "target_unit": target.unit,
                "message": (
                    f"Unit changed from {source.unit} to {target.unit} "
                    f"between {source.layer} and {target.layer}."
                ),
                "evidence": [
                    item.model_dump(mode="json")
                    for item in evidence_items
                ],
                "limitations": [
                    "Different units may be legitimate if a conversion "
                    "is expected. Conversion rules are not implemented yet."
                ],
            }

        # Detect a value difference across a connection.
        if source.value != target.value:
            result = DiagnosticEvidence(
                fault_type="value_divergence",
                source_layer=source.layer,
                target_layer=target.layer,
                expected_value=source.value,
                observed_value=target.value,
                unit=target.unit,
                confidence=0.0,
                evidence=evidence_items,
                explanation=(
                    f"The value changed from {source.value} at "
                    f"{source.layer} to {target.value} at {target.layer}."
                ),
                limitations=[
                    "A value difference identifies a point of divergence, "
                    "but does not by itself prove the root cause.",
                    "Expected transformations between components are "
                    "not modelled yet.",
                ],
            )

            return {
                "status": "fault_detected",
                "fault_layer": target.layer,
                "source_layer": source.layer,
                "target_layer": target.layer,
                **result.model_dump(mode="json"),
            }

    # 3. No divergence was found.
    return {
        "status": "healthy",
        "message": (
            "No obvious fault detected across the defined system connections."
        ),
        "limitations": [
            "This checks reported telemetry values and statuses only. "
            "It does not establish that the entire system is healthy."
        ],
    }
