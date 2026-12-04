from simulator.system_simulator import SystemSimulator
from simulator.fault_injector import FaultInjector
from diagnostics.engine import diagnose


def evaluate_scenario(
    name,
    telemetry,
    system,
    expected_status,
    expected_fault_type=None
):

    result = diagnose(telemetry.readings, system)

    actual_status = result.get("status")

    # Collect all detected fault types
    if actual_status == "multiple_faults":
        actual_fault_types = {
            fault["fault_type"]
            for fault in result["faults"]
        }

    elif result.get("fault_type"):
        actual_fault_types = {result["fault_type"]}

    else:
        actual_fault_types = set()

    # Support both one fault and multiple faults
    if isinstance(expected_fault_type, list):
        expected_fault_types = set(expected_fault_type)

    elif expected_fault_type:
        expected_fault_types = {expected_fault_type}

    else:
        expected_fault_types = set()

    passed = (
        actual_status == expected_status
        and actual_fault_types == expected_fault_types
    )

    return {
        "scenario": name,
        "expected": ", ".join(sorted(expected_fault_types))
            or expected_status,
        "actual": ", ".join(sorted(actual_fault_types))
            or actual_status,
        "result": "PASS" if passed else "FAIL",
        "details": result
    }


def run_evaluation():

    simulator = SystemSimulator()

    healthy_telemetry = simulator.generate_telemetry()
    system = simulator.system

    scenarios = [

        (
            "Healthy System",
            healthy_telemetry,
            "healthy",
            None
        ),

        (
            "API Scaling Error",
            FaultInjector.inject_api_scaling_error(
                healthy_telemetry
            ),
            "fault_detected",
            "value_divergence"
        ),

        (
            "Sensor Failure",
            FaultInjector.inject_sensor_failure(
                healthy_telemetry
            ),
            "fault_detected",
            "telemetry_failure"
        ),

        (
            "Unit Mismatch",
            FaultInjector.inject_unit_mismatch(
                healthy_telemetry
            ),
            "fault_detected",
            "unit_mismatch"
        ),

        (
            "Missing Telemetry",
            FaultInjector.inject_missing_telemetry(
                healthy_telemetry
            ),
            "insufficient_data",
            "missing_telemetry"
        ),

        (
            "Stale Telemetry",
            FaultInjector.inject_stale_telemetry(
                healthy_telemetry,
                age_seconds=15
            ),
            "fault_detected",
            "stale_telemetry"
        ),

        (
            "Multiple Simultaneous Faults",
            FaultInjector.inject_multiple_faults(
                healthy_telemetry
            ),
            "multiple_faults",
            [
                "telemetry_failure",
                "stale_telemetry",
                "value_divergence"
            ]
        )
    ]

    results = []

    for name, telemetry, expected_status, expected_fault in scenarios:

        result = evaluate_scenario(
            name,
            telemetry,
            system,
            expected_status,
            expected_fault
        )

        results.append(result)

    print("\n==============================================")
    print("       OTTRUMAI AI - DIAGNOSTIC EVALUATION")
    print("==============================================")

    print(
        f"\n{'SCENARIO':<32}"
        f"{'EXPECTED STATUS':<20}"
        f"{'ACTUAL STATUS':<20}"
        f"{'RESULT'}"
    )

    print("-" * 95)

    for result in results:

        print(
            f"{result['scenario']:<32}"
            f"{result['expected'][:19]:<20}"
            f"{result['actual'][:19]:<20}"
            f"{result['result']}"
        )

    passed = sum(
        1 for result in results
        if result["result"] == "PASS"
    )

    total = len(results)
    failed = total - passed

    print("\n==============================================")
    print(f"TOTAL SCENARIOS : {total}")
    print(f"PASSED          : {passed}")
    print(f"FAILED          : {failed}")
    print(f"PASS RATE       : {(passed / total) * 100:.1f}%")
    print("==============================================")

    # Historical temporal progression scenario
    historical = simulator.generate_historical_scenario()
    temporal_result = diagnose(
        historical[-1].readings, system, historical_snapshots=historical[:-1]
    )["temporal_analysis"]
    print("\n===== HISTORICAL TEMPORAL ANALYSIS =====")
    print("Snapshots:", temporal_result["snapshot_count"])
    print("Observations:", temporal_result["observation_count"])
    print("First observed anomaly:", temporal_result["first_observed_anomaly"])
    print("Temporal candidates:", temporal_result["temporal_relationship_count"])
    for relationship in temporal_result["temporal_relationships"]:
        print(
            f"{relationship['earlier_component']} -> {relationship['later_component']} | "
            f"{relationship['time_difference_seconds']}s | "
            f"Causation confirmed: {relationship['causation_confirmed']}"
        )

    # Print detailed multiple-fault report
    multiple_result = results[-1]["details"]

    print("\n===== MULTI-FAULT DIAGNOSTIC REPORT =====")
    print(f"Overall status: {multiple_result['status']}")
    print(f"Faults detected: {multiple_result['fault_count']}")

    for index, fault in enumerate(multiple_result["faults"], 1):

        print(f"\n{index}. {fault['fault_layer']}")
        print(f"   Type: {fault['fault_type']}")
        print(f"   Message: {fault['message']}")
        print(f"   Severity: {fault['severity']}")
        print(f"   Priority: {fault['priority']}")

    print("\n===== FAULT CORRELATION REPORT =====")
    for correlation in multiple_result["correlations"]:
        print(
            f"\n{correlation['upstream_fault']} "
            f"-> {correlation['downstream_fault']}"
        )
        print(
            f"Relationship: {correlation['relationship']}"
        )
        print(
            f"Path: {' -> '.join(correlation['path'])}"
        )
    # Print Root Cause Analysis Report
    rca = multiple_result.get("root_cause_analysis", {})

    print("\n===== ROOT CAUSE ANALYSIS =====")
    print(f"Status: {rca.get('status')}")

    primary = rca.get("primary_candidate")

    if primary:
        print("\nPrimary Candidate:")
        print(f"Component: {primary['component']}")
        print(f"Fault Type: {primary['fault_type']}")
        print(
            f"Downstream Fault Count: "
            f"{primary['downstream_fault_count']}"
        )

        print("\nDownstream Faults:")
        for fault in primary["downstream_faults"]:
            print(
                f"- {fault['component']} "
                f"({fault['fault_type']})"
            )
            print(
                f"  Path: {' -> '.join(fault['path'])}"
            )

        print("\nUpstream Faults:")
        for fault in primary["upstream_faults"]:
            print(
                f"- {fault['component']} "
                f"({fault['fault_type']})"
            )

        print("\nObserved Divergences:")

        for divergence in rca.get("observed_divergences", []):
            print(
                f"\n{divergence['source_layer']} "
                f"-> {divergence['target_layer']}"
            )
            print(f"Expected: {divergence['expected_value']}")
            print(f"Observed: {divergence['observed_value']}")
            print(f"Unit: {divergence['unit']}")

        print(f"\nConfidence: {rca.get('confidence')}")

        print("\nLimitations:")
        for limitation in rca.get("limitations", []):
            print(f"- {limitation}")
        # Print Fault Propagation Analysis
        propagation = multiple_result.get(
            "propagation_analysis", {}
        )

        print("\n===== FAULT PROPAGATION ANALYSIS =====")

        print(
            "Relationship Count:",
            propagation.get("relationship_count")
        )

        for relationship in propagation.get("relationships", []):

            print(
                f"\n{relationship['upstream_component']} "
                f"-> {relationship['downstream_component']}"
            )

            print("Path:", " -> ".join(relationship["path"]))
            print("Relationship:", relationship["relationship"])
            print(
                "Causation Confirmed:",
                relationship["causation_confirmed"]
            )

        print("\nUnconnected Fault Pairs:")

    for pair in propagation.get("unconnected_fault_pairs", []):
        print(pair)

    # Print Cross-Layer Fault Localization
    localization = multiple_result.get("cross_layer_localization", {})

    print("\n===== CROSS-LAYER FAULT LOCALIZATION =====")
    print("Status:", localization.get("status"))
    print("First observed anomaly component:",
          localization.get("first_observed_anomaly_component"))

    start_point = localization.get("investigation_start_point")
    if start_point:
        print("\nInvestigation Starting Point:", start_point["component"])
        print("Fault Types:", ", ".join(start_point["fault_types"]))
        print("Evidence Points:", start_point["evidence_points"])
        print("Evidence:")
        for item in start_point["evidence"]:
            print("-", item)

    print("\nRanked Candidates:")
    for candidate in localization.get("ranked_candidates", []):
        print(
            f"- {candidate['component']}: "
            f"{candidate['evidence_points']} evidence points"
        )

    print("\nObserved Divergence Boundaries:")
    for boundary in localization.get("observed_divergence_boundaries", []):
        print(
            f"- {boundary['source_component']} -> "
            f"{boundary['target_component']} "
            f"({boundary['fault_type']})"
        )

    print("\nScoring Note:", localization.get("scoring_note"))
    print("Limitations:")
    for limitation in localization.get("limitations", []):
        print("-", limitation)


if __name__ == "__main__":
    run_evaluation()
