from simulator.accuracy_evaluation import run_accuracy_evaluation


def test_controlled_accuracy_evaluation_passes_all_scenarios():
    result = run_accuracy_evaluation()
    assert result["scenario_count"] == 6
    assert result["passed"] == 6
    assert result["failed"] == 0


def test_metrics_are_bounded_and_expose_limitations():
    result = run_accuracy_evaluation()
    for metric_name in ("code_detection", "telemetry_detection"):
        metric = result[metric_name]
        assert 0.0 <= metric["precision"] <= 1.0
        assert 0.0 <= metric["recall"] <= 1.0
        assert 0.0 <= metric["f1_score"] <= 1.0
    assert result["limitations"]


if __name__ == "__main__":
    test_controlled_accuracy_evaluation_passes_all_scenarios()
    test_metrics_are_bounded_and_expose_limitations()
    print("All accuracy evaluation tests passed.")
