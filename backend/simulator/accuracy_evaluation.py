from datetime import datetime, timezone

from diagnostics.unified import run_unified_diagnosis
from models.system import Component, Connection, SystemDefinition
from models.telemetry import Reading


def _system():
    return SystemDefinition(
        system="evaluation-iot",
        components=[
            Component(id="sensor", type="temperature_sensor"),
            Component(id="esp32", type="microcontroller"),
            Component(id="api", type="backend_api"),
            Component(id="database", type="database")
        ],
        connections=[
            Connection(source="sensor", target="esp32"),
            Connection(source="esp32", target="api"),
            Connection(source="api", target="database")
        ]
    )


def _readings(statuses=None):
    statuses = statuses or {}
    now = datetime.now(timezone.utc)
    return [
        Reading(
            layer=component,
            value=24.0,
            unit="C",
            timestamp=now,
            status=statuses.get(component, "ok")
        )
        for component in ("sensor", "esp32", "api", "database")
    ]


def build_scenarios():
    """Controlled scenarios with explicit expected evidence, not causal labels."""
    return [
        {
            "name": "healthy_system",
            "readings": _readings(),
            "source_files": [],
            "expected_code_rules": set(),
            "expected_telemetry_faults": set(),
            "expected_combined_component": None,
            "expected_unmapped": 0
        },
        {
            "name": "sensor_code_and_runtime_evidence",
            "readings": _readings({"sensor": "error"}),
            "source_files": [{
                "path": "firmware/sensor/driver.cpp",
                "content": 'const char* password = "evaluation-secret-123";'
            }],
            "expected_code_rules": {"SEC001"},
            "expected_telemetry_faults": {"telemetry_failure"},
            "expected_combined_component": "sensor",
            "expected_unmapped": 0
        },
        {
            "name": "unrelated_code_warning",
            "readings": _readings({"sensor": "error"}),
            "source_files": [{
                "path": "firmware/api/client.py",
                "content": "requests.get(url, verify=False)"
            }],
            "expected_code_rules": {"SEC002"},
            "expected_telemetry_faults": {"telemetry_failure"},
            "expected_combined_component": None,
            "expected_unmapped": 0
        },
        {
            "name": "telemetry_only_fault",
            "readings": _readings({"api": "error"}),
            "source_files": [],
            "expected_code_rules": set(),
            "expected_telemetry_faults": {"telemetry_failure"},
            "expected_combined_component": None,
            "expected_unmapped": 0
        },
        {
            "name": "code_only_finding",
            "readings": _readings(),
            "source_files": [{
                "path": "firmware/esp32/main.cpp",
                "content": "void loop() { delay(5000); }"
            }],
            "expected_code_rules": {"FW001"},
            "expected_telemetry_faults": set(),
            "expected_combined_component": None,
            "expected_unmapped": 0
        },
        {
            "name": "unmapped_code_finding",
            "readings": _readings(),
            "source_files": [{
                "path": "shared/config.py",
                "content": "requests.get(url, verify=False)"
            }],
            "expected_code_rules": {"SEC002"},
            "expected_telemetry_faults": set(),
            "expected_combined_component": None,
            "expected_unmapped": 1
        }
    ]


def _metrics(true_positive, false_positive, false_negative):
    precision = (
        true_positive / (true_positive + false_positive)
        if true_positive + false_positive else 1.0
    )
    recall = (
        true_positive / (true_positive + false_negative)
        if true_positive + false_negative else 1.0
    )
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0.0
    )
    return {
        "true_positive": true_positive,
        "false_positive": false_positive,
        "false_negative": false_negative,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1_score": round(f1, 3)
    }


def run_accuracy_evaluation():
    system = _system()
    rows = []
    code_tp = code_fp = code_fn = 0
    telemetry_tp = telemetry_fp = telemetry_fn = 0
    localization_total = localization_correct = 0
    combined_total = combined_correct = 0

    for scenario in build_scenarios():
        report = run_unified_diagnosis(
            readings=scenario["readings"],
            system=system,
            source_files=scenario["source_files"]
        )
        actual_code = {
            item["rule_id"] for item in report["code_analysis"]["findings"]
        }
        expected_code = scenario["expected_code_rules"]
        code_tp += len(actual_code & expected_code)
        code_fp += len(actual_code - expected_code)
        code_fn += len(expected_code - actual_code)

        actual_telemetry = {
            fault["fault_type"]
            for fault in report["telemetry_diagnosis"].get("faults", [])
        }
        expected_telemetry = scenario["expected_telemetry_faults"]
        telemetry_tp += len(actual_telemetry & expected_telemetry)
        telemetry_fp += len(actual_telemetry - expected_telemetry)
        telemetry_fn += len(expected_telemetry - actual_telemetry)

        expected_component = scenario["expected_combined_component"]
        if expected_component:
            localization_total += 1
            ranked = report["investigation_candidates"]
            if ranked and ranked[0]["component"] == expected_component:
                localization_correct += 1
            combined_total += 1
            if any(
                item["component"] == expected_component
                and len(item["evidence_sources"]) == 2
                for item in ranked
            ):
                combined_correct += 1

        scenario_pass = (
            actual_code == expected_code
            and actual_telemetry == expected_telemetry
            and report["summary"]["unmapped_code_finding_count"]
                == scenario["expected_unmapped"]
            and (
                expected_component is None
                or any(
                    item["component"] == expected_component
                    and len(item["evidence_sources"]) == 2
                    for item in report["investigation_candidates"]
                )
            )
        )
        rows.append({
            "scenario": scenario["name"],
            "result": "PASS" if scenario_pass else "FAIL",
            "actual_code_rules": sorted(actual_code),
            "actual_telemetry_faults": sorted(actual_telemetry),
            "top_investigation_candidate": (
                report["investigation_candidates"][0]["component"]
                if report["investigation_candidates"] else None
            ),
            "unmapped_code_findings": report["summary"]["unmapped_code_finding_count"]
        })

    return {
        "scenario_count": len(rows),
        "passed": sum(row["result"] == "PASS" for row in rows),
        "failed": sum(row["result"] == "FAIL" for row in rows),
        "scenario_results": rows,
        "code_detection": _metrics(code_tp, code_fp, code_fn),
        "telemetry_detection": _metrics(telemetry_tp, telemetry_fp, telemetry_fn),
        "localization": {
            "evaluated_scenarios": localization_total,
            "top1_correct": localization_correct,
            "top1_accuracy": round(
                localization_correct / localization_total, 3
            ) if localization_total else None
        },
        "combined_evidence": {
            "evaluated_scenarios": combined_total,
            "correctly_linked": combined_correct,
            "link_rate": round(
                combined_correct / combined_total, 3
            ) if combined_total else None
        },
        "limitations": [
            "Metrics apply only to these hand-authored controlled scenarios.",
            "Expected labels are scenario annotations, not independently verified production ground truth.",
            "Top-1 localization is evaluated only where a combined-evidence component is explicitly labelled.",
            "These results do not establish real-world accuracy, causal correctness, or generalization to unseen systems."
        ]
    }


if __name__ == "__main__":
    result = run_accuracy_evaluation()
    print("\n===== OTTRUMAI AI: DIAGNOSTIC ACCURACY EVALUATION =====")
    for row in result["scenario_results"]:
        print(
            f"{row['scenario']:<38} {row['result']:<5} "
            f"top_candidate={row['top_investigation_candidate']}"
        )
    print(f"\nScenarios: {result['scenario_count']}")
    print(f"Passed: {result['passed']} | Failed: {result['failed']}")
    print("Code detection:", result["code_detection"])
    print("Telemetry detection:", result["telemetry_detection"])
    print("Localization:", result["localization"])
    print("Combined evidence:", result["combined_evidence"])
    print("Limitations:")
    for limitation in result["limitations"]:
        print("-", limitation)
