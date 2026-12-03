from diagnostics.correlation import find_path


def analyze_root_cause(faults: list, graph: dict) -> dict:

    if not faults:
        return {
            "status": "no_faults",
            "primary_candidate": None,
            "candidates": [],
            "observed_divergences": []
        }

    candidates = []
    observed_divergences = []

    # STEP 1: Analyse every detected fault

    for fault in faults:

        layer = fault.get("fault_layer")

        if not layer:
            continue

        downstream_faults = []
        upstream_faults = []

        # Find other faults downstream
        for other_fault in faults:

            other_layer = other_fault.get("fault_layer")

            if not other_layer or other_layer == layer:
                continue

            downstream_path = find_path(
                graph, layer, other_layer
            )

            if downstream_path:
                downstream_faults.append({
                    "component": other_layer,
                    "fault_type": other_fault["fault_type"],
                    "path": downstream_path
                })

            # Find other faults upstream
            upstream_path = find_path(
                graph, other_layer, layer
            )

            if upstream_path:
                upstream_faults.append({
                    "component": other_layer,
                    "fault_type": other_fault["fault_type"],
                    "path": upstream_path
                })

        candidates.append({
            "component": layer,
            "fault_type": fault["fault_type"],
            "message": fault.get("message"),
            "downstream_fault_count": len(downstream_faults),
            "downstream_faults": downstream_faults,
            "upstream_faults": upstream_faults,
            "classification": "structural_fault_candidate",
            "confidence": 0.0
        })

        # STEP 2: Extract value divergence evidence

        if fault.get("fault_type") == "value_divergence":

            evidence = fault.get("evidence", {})

            observed_divergences.append({
                "source_layer": fault.get("source_layer"),
                "target_layer": fault.get("target_layer"),
                "expected_value": evidence.get("expected_value"),
                "observed_value": evidence.get("observed_value"),
                "unit": evidence.get("unit"),
                "evidence": evidence.get("evidence", []),
                "classification": "observed_value_divergence"
            })

    # STEP 3: Rank structural candidates

    candidates.sort(
        key=lambda candidate: candidate["downstream_fault_count"],
        reverse=True
    )

    primary_candidate = candidates[0] if candidates else None

    # STEP 4: Generate RCA report

    return {
        "status": "investigation_required",
        "primary_candidate": primary_candidate,
        "candidates": candidates,
        "observed_divergences": observed_divergences,
        "confidence": 0.0,
        "limitations": [
            "Structural relationships do not establish causation.",
            "A fault with more downstream anomalies is not necessarily "
            "the actual root cause.",
            "A value divergence identifies an observed boundary, "
            "not necessarily the location of the underlying defect.",
            "Further firmware, code, configuration and log analysis "
            "is required."
        ]
    }