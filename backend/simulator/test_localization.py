from diagnostics.localization import localize_faults


def test_localization_combines_temporal_and_boundary_evidence():
    graph = {
        "sensor": ["esp32"],
        "esp32": ["mqtt"],
        "mqtt": ["api"],
        "api": ["database"],
        "database": ["frontend"],
        "frontend": []
    }
    faults = [
        {"fault_type": "telemetry_failure", "fault_layer": "sensor"},
        {"fault_type": "stale_telemetry", "fault_layer": "api"},
        {
            "fault_type": "value_divergence",
            "fault_layer": "database",
            "source_layer": "api",
            "target_layer": "database",
            "message": "Value changed at database."
        }
    ]
    temporal = {"first_observed_anomaly": {"component": "sensor"}}

    report = localize_faults(faults, graph, temporal)

    assert report["status"] == "investigation_required"
    assert report["investigation_start_point"]["component"] == "sensor"
    assert report["first_observed_anomaly_component"] == "sensor"
    assert report["observed_divergence_boundaries"][0]["target_component"] == "database"
    assert "not probabilities" in report["scoring_note"]


def test_localization_healthy_system():
    report = localize_faults([], {"sensor": []}, {})
    assert report["status"] == "no_faults"
    assert report["investigation_start_point"] is None
    assert report["ranked_candidates"] == []


if __name__ == "__main__":
    test_localization_combines_temporal_and_boundary_evidence()
    test_localization_healthy_system()
    print("All cross-layer localization tests passed.")
