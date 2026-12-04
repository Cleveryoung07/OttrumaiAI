from diagnostics.correlation import find_path


def localize_faults(faults: list, graph: dict, temporal_report: dict | None = None) -> dict:
    """Rank investigation candidates from observed faults, graph paths and history.

    Evidence points are transparent ranking aids, not probabilities.
    """
    temporal_report = temporal_report or {}
    records = {}
    for fault in faults:
        component = fault.get("fault_layer") or fault.get("target_layer")
        if component:
            records.setdefault(component, []).append(fault)

    boundaries = []
    for fault in faults:
        if fault.get("fault_type") not in {"value_divergence", "unit_mismatch"}:
            continue
        source = fault.get("source_layer")
        target = fault.get("target_layer") or fault.get("fault_layer")
        if source and target:
            boundaries.append({
                "source_component": source,
                "target_component": target,
                "fault_type": fault["fault_type"],
                "message": fault.get("message"),
                "classification": "observed_divergence_boundary"
            })

    first = temporal_report.get("first_observed_anomaly")
    first_component = first.get("component") if first else None
    candidates = []

    for component, component_faults in records.items():
        downstream = [
            other for other in records
            if other != component and find_path(graph, component, other)
        ]
        upstream = [
            other for other in records
            if other != component and find_path(graph, other, component)
        ]
        evidence = []
        points = 0

        if component == first_component:
            evidence.append("earliest_component_error_in_supplied_history")
            points += 3

        if any(b["target_component"] == component for b in boundaries):
            evidence.append("target_of_observed_divergence_boundary")
            points += 2

        if downstream:
            evidence.append("faulted_downstream_components_exist")
            points += min(len(downstream), 2)

        if upstream:
            evidence.append("faulted_upstream_components_exist")

        candidates.append({
            "component": component,
            "fault_types": sorted({f["fault_type"] for f in component_faults}),
            "evidence_points": points,
            "evidence": evidence,
            "faulted_upstream_components": upstream,
            "faulted_downstream_components": downstream,
            "classification": "investigation_candidate"
        })

    candidates.sort(key=lambda item: (-item["evidence_points"], item["component"]))
    status = "no_faults" if not faults else (
        "investigation_required" if candidates or boundaries
        else "insufficient_localization_evidence"
    )

    return {
        "status": status,
        "investigation_start_point": candidates[0] if candidates else None,
        "ranked_candidates": candidates,
        "observed_divergence_boundaries": boundaries,
        "first_observed_anomaly_component": first_component,
        "scoring_note": (
            "Evidence points rank investigation candidates only; they are not "
            "probabilities, calibrated confidence, or proof of cause."
        ),
        "limitations": [
            "A divergence boundary identifies where two observed values first differ, not necessarily where the defect originated.",
            "The earliest supplied anomaly is only the first error in the supplied history, not necessarily the physical fault onset.",
            "Graph reachability indicates architectural dependency, not confirmed propagation.",
            "Localization quality depends on telemetry coverage, timestamp quality, and system-graph accuracy."
        ]
    }
