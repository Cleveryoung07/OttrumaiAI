from datetime import datetime, timedelta, timezone

from diagnostics.engine import diagnose
from simulator.fault_simulation_v2 import FaultSimulationV2


def test_packet_loss_is_detected_as_missing_telemetry():
    sim = FaultSimulationV2()
    baseline = sim.healthy()
    faulty = sim.packet_loss(baseline, "mqtt")

    report = diagnose(faulty.readings, sim.simulator.system)
    assert any(
        fault["fault_type"] == "missing_telemetry"
        and fault["fault_layer"] == "mqtt"
        for fault in report["faults"]
    )
    assert len(baseline.readings) == 6


def test_delayed_reading_is_detected_as_stale():
    sim = FaultSimulationV2()
    faulty = sim.delayed_reading(sim.healthy(), "api", 15)

    report = diagnose(faulty.readings, sim.simulator.system)
    assert any(
        fault["fault_type"] == "stale_telemetry"
        and fault["fault_layer"] == "api"
        for fault in report["faults"]
    )


def test_corrupted_value_is_detected_at_downstream_boundary():
    sim = FaultSimulationV2()
    baseline = sim.healthy()
    faulty = sim.corrupted_value(baseline, "database", 10.0)

    report = diagnose(faulty.readings, sim.simulator.system)
    assert any(
        fault["fault_type"] == "value_divergence"
        and fault["target_layer"] == "database"
        for fault in report["faults"]
    )
    assert baseline.readings[4].value == 84.7


def test_independent_failures_are_both_reported():
    sim = FaultSimulationV2()
    faulty = sim.independent_failures(
        sim.healthy(), ("sensor", "database")
    )

    report = diagnose(faulty.readings, sim.simulator.system)
    failed_components = {
        fault["fault_layer"]
        for fault in report["faults"]
        if fault["fault_type"] == "telemetry_failure"
    }
    assert failed_components == {"sensor", "database"}


def test_recovery_history_preserves_failure_and_recovery_observations():
    sim = FaultSimulationV2()
    history = sim.recovery_sequence(
        start=datetime.now(timezone.utc) - timedelta(seconds=4)
    )
    report = diagnose(
        history[-1].readings,
        sim.simulator.system,
        historical_snapshots=history[:-1]
    )
    events = report["temporal_analysis"]["component_errors"]
    assert any(event["component"] == "sensor" for event in events)
    assert any(event["component"] == "database" for event in events)
    assert report["temporal_analysis"]["snapshot_count"] == 4


def test_simulation_scenarios_do_not_mutate_shared_baseline():
    sim = FaultSimulationV2()
    scenarios = sim.build_scenarios()
    baseline = scenarios["healthy"]
    assert len(baseline.readings) == 6
    assert all(reading.value == 84.7 for reading in baseline.readings)
    assert all(reading.status == "ok" for reading in baseline.readings)


if __name__ == "__main__":
    tests = [
        test_packet_loss_is_detected_as_missing_telemetry,
        test_delayed_reading_is_detected_as_stale,
        test_corrupted_value_is_detected_at_downstream_boundary,
        test_independent_failures_are_both_reported,
        test_recovery_history_preserves_failure_and_recovery_observations,
        test_simulation_scenarios_do_not_mutate_shared_baseline
    ]
    for test in tests:
        test()
    print("All fault simulation v2 tests passed.")
