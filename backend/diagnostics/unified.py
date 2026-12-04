from diagnostics.code_analyzer import analyze_source_files
from diagnostics.engine import diagnose
from diagnostics.robustness import analyze_telemetry_quality


def _component_matches_path(component_id: str, file_path: str) -> bool:
    """Match only explicit component-name tokens in a supplied source path."""
    normalized = file_path.replace("\\", "/").lower()
    tokens = {
        token for token in normalized.replace(".", "/").replace("-", "/").replace("_", "/").split("/")
        if token
    }
    return component_id.lower() in tokens


def run_unified_diagnosis(
    readings,
    system,
    source_files,
    historical_snapshots=None,
    quality_now=None,
    max_clock_skew_seconds=5.0
) -> dict:
    """Combine telemetry, code, and telemetry-quality evidence without asserting causation."""
    quality_report = analyze_telemetry_quality(
        readings,
        system,
        now=quality_now,
        max_clock_skew_seconds=max_clock_skew_seconds
    )
    telemetry_report = diagnose(
        readings,
        system,
        historical_snapshots=historical_snapshots
    )
    code_report = analyze_source_files(source_files)

    telemetry_faults = telemetry_report.get("faults", [])
    faults_by_component = {}
    for fault in telemetry_faults:
        component = fault.get("fault_layer") or fault.get("target_layer")
        if component:
            faults_by_component.setdefault(component, []).append(fault)

    code_by_component = {}
    unmapped_findings = []
    linked_findings = []

    for finding in code_report["findings"]:
        matched_components = [
            component.id
            for component in system.components
            if _component_matches_path(component.id, finding["file_path"])
        ]
        if not matched_components:
            unmapped_findings.append(finding)
            continue

        for component in matched_components:
            code_by_component.setdefault(component, []).append(finding)
            linked_findings.append({
                "component": component,
                "rule_id": finding["rule_id"],
                "severity": finding["severity"],
                "file_path": finding["file_path"],
                "line": finding["line"],
                "telemetry_fault_types": sorted({
                    fault["fault_type"]
                    for fault in faults_by_component.get(component, [])
                }),
                "relationship": (
                    "code_and_telemetry_evidence_on_same_component"
                    if component in faults_by_component
                    else "code_finding_component_path_match"
                ),
                "causation_confirmed": False
            })

    candidates = []
    all_components = set(faults_by_component) | set(code_by_component)
    for component in all_components:
        component_faults = faults_by_component.get(component, [])
        component_findings = code_by_component.get(component, [])
        candidates.append({
            "component": component,
            "telemetry_fault_count": len(component_faults),
            "code_finding_count": len(component_findings),
            "telemetry_fault_types": sorted({
                fault["fault_type"] for fault in component_faults
            }),
            "code_rule_ids": sorted({
                finding["rule_id"] for finding in component_findings
            }),
            "evidence_sources": [
                source for source, present in (
                    ("telemetry", bool(component_faults)),
                    ("static_code_analysis", bool(component_findings))
                ) if present
            ],
            "classification": "combined_investigation_candidate"
        })

    candidates.sort(
        key=lambda item: (
            -(int(bool(item["telemetry_fault_count"])) + int(bool(item["code_finding_count"]))),
            -(item["telemetry_fault_count"] + item["code_finding_count"]),
            item["component"]
        )
    )

    has_telemetry = bool(telemetry_faults)
    has_code = bool(code_report["findings"])
    if has_telemetry and has_code:
        status = "combined_findings_detected"
    elif has_telemetry:
        status = "telemetry_findings_only"
    elif has_code:
        status = "code_findings_only"
    else:
        status = "no_findings_detected"

    return {
        "status": status,
        "telemetry_status": telemetry_report.get("status"),
        "code_analysis_status": code_report["status"],
        "telemetry_quality_status": quality_report["status"],
        "summary": {
            "telemetry_fault_count": len(telemetry_faults),
            "code_finding_count": code_report["finding_count"],
            "telemetry_quality_finding_count": quality_report["finding_count"],
            "telemetry_quality_high_severity_count": quality_report["high_severity_count"],
            "telemetry_quality_medium_severity_count": quality_report["medium_severity_count"],
            "components_with_combined_evidence": sum(
                1 for item in candidates
                if len(item["evidence_sources"]) == 2
            ),
            "unmapped_code_finding_count": len(unmapped_findings)
        },
        "investigation_candidates": candidates,
        "evidence_links": linked_findings,
        "unmapped_code_findings": unmapped_findings,
        "telemetry_quality": quality_report,
        "telemetry_diagnosis": telemetry_report,
        "code_analysis": code_report,
        "limitations": [
            "Telemetry quality findings describe the supplied data, not the physical health of a component.",
            "Quality findings are reported alongside diagnosis; they do not silently remove or repair readings.",
            "A code finding and telemetry fault mapped to the same component are co-located evidence, not proof that the code finding caused the telemetry fault.",
            "Source-to-component mapping is intentionally conservative and uses explicit component-name tokens in supplied file paths only.",
            "Findings in files whose paths do not identify a system component remain unmapped.",
            "Static-analysis patterns do not prove a runtime defect, exploitability, or execution path.",
            "Existing telemetry localization and temporal relationships remain investigation aids, not confirmed causal conclusions."
        ]
    }
