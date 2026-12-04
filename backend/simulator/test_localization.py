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


def test_conflicting_temporal_and_divergence_evidence():
    graph = {
        "sensor": ["esp32"],
        "esp32": ["mqtt"],
        "mqtt": ["api"],
        "api": ["database"],
        "database": ["frontend"],
        "frontend": []
    }

    faults = [
        {
            "fault_type": "telemetry_failure",
            "fault_layer": "sensor"
        },
        {
            "fault_type": "stale_telemetry",
            "fault_layer": "api"
        },
        {
            "fault_type": "value_divergence",
            "fault_layer": "database",
            "source_layer": "api",
            "target_layer": "database",
            "message": "Expected 84.7, observed 847.0"
        }
    ]

    temporal = {
        "first_observed_anomaly": {
            "component": "sensor"
        }
    }

    report = localize_faults(faults, graph, temporal)

    # Earliest anomaly and divergence boundary must remain distinct
    assert report["first_observed_anomaly_component"] == "sensor"

    boundaries = report["observed_divergence_boundaries"]

    assert boundaries[0]["source_component"] == "api"
    assert boundaries[0]["target_component"] == "database"

    # Both components must remain available for investigation
    candidates = {
        item["component"]: item
        for item in report["ranked_candidates"]
    }

    assert "sensor" in candidates
    assert "database" in candidates

    # The ranking must not claim that either component is proven
    assert candidates["sensor"]["classification"] == "investigation_candidate"
    assert candidates["database"]["classification"] == "investigation_candidate"

    print("Conflicting evidence test passed.")
    
if __name__ == "__main__":
    test_localization_combines_temporal_and_boundary_evidence()
    test_localization_healthy_system()
    print("All cross-layer localization tests passed.")

