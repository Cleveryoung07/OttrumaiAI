from diagnostics.correlation import find_path


def analyze_fault_propagation(faults: list, graph: dict) -> dict:

    relationships = []
    independent_faults = []

    # Compare every pair of detected faults
    for i in range(len(faults)):

        for j in range(i + 1, len(faults)):

            first = faults[i]
            second = faults[j]

            first_layer = first.get("fault_layer")
            second_layer = second.get("fault_layer")

            if not first_layer or not second_layer:
                continue

            # Check whether first fault is upstream
            forward_path = find_path(
                graph,
                first_layer,
                second_layer
            )

            # Check whether second fault is upstream
            reverse_path = find_path(
                graph,
                second_layer,
                first_layer
            )

            if forward_path:

                relationships.append({
                    "upstream_component": first_layer,
                    "downstream_component": second_layer,
                    "upstream_fault": first["fault_type"],
                    "downstream_fault": second["fault_type"],
                    "path": forward_path,
                    "relationship": "structural_dependency",
                    "causation_confirmed": False
                })

            elif reverse_path:

                relationships.append({
                    "upstream_component": second_layer,
                    "downstream_component": first_layer,
                    "upstream_fault": second["fault_type"],
                    "downstream_fault": first["fault_type"],
                    "path": reverse_path,
                    "relationship": "structural_dependency",
                    "causation_confirmed": False
                })

            else:

                independent_faults.append({
                    "first_component": first_layer,
                    "second_component": second_layer,
                    "relationship": "no_known_dependency_path"
                })

    return {
        "relationship_count": len(relationships),
        "relationships": relationships,
        "unconnected_fault_pairs": independent_faults,
        "limitations": [
            "A dependency path does not prove fault propagation.",
            "Faults without a dependency path may still share an "
            "external cause.",
            "Temporal and telemetry evidence are needed to establish "
            "actual propagation."
        ]
    }