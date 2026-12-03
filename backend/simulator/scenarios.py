from simulator.system_simulator import SystemSimulator
from simulator.fault_injector import FaultInjector

from diagnostics.engine import diagnose


def run_api_scaling_scenario():

    simulator = SystemSimulator()

    print("\n===== HEALTHY SYSTEM =====")

    healthy_telemetry = simulator.generate_telemetry()

    for reading in healthy_telemetry.readings:
        print(f"{reading.layer}: {reading.value} {reading.unit}")

    print("\n===== INJECTING API SCALING ERROR =====")

    faulty_telemetry = FaultInjector.inject_api_scaling_error(
        healthy_telemetry
    )

    for reading in faulty_telemetry.readings:
        print(f"{reading.layer}: {reading.value} {reading.unit}")

    print("\n===== OTTRUMAI AI DIAGNOSIS =====")

    result = diagnose(
        faulty_telemetry.readings,
        simulator.system
    )

    print(result)
def run_sensor_failure_scenario():
    simulator = SystemSimulator()

    healthy_telemetry = simulator.generate_telemetry()

    faulty_telemetry = FaultInjector.inject_sensor_failure(
        healthy_telemetry
    )

    print("\n===== SENSOR FAILURE SCENARIO =====")

    for reading in faulty_telemetry.readings:
        print(
            f"{reading.layer}: "
            f"{reading.value} {reading.unit} "
            f"[{reading.status}]"
        )

    print("\n===== OTTRUMAI AI DIAGNOSIS =====")

    result = diagnose(
        faulty_telemetry.readings,
        simulator.system
    )

    print(result)
def run_unit_mismatch_scenario():
    simulator = SystemSimulator()

    healthy_telemetry = simulator.generate_telemetry()

    faulty_telemetry = FaultInjector.inject_unit_mismatch(
        healthy_telemetry
    )

    print("\n===== UNIT MISMATCH SCENARIO =====")

    for reading in faulty_telemetry.readings:
        print(
            f"{reading.layer}: "
            f"{reading.value} {reading.unit} "
            f"[{reading.status}]"
        )

    print("\n===== OTTRUMAI AI DIAGNOSIS =====")

    result = diagnose(
        faulty_telemetry.readings,
        simulator.system
    )

    print(result)
def run_missing_telemetry_scenario():
    simulator = SystemSimulator()

    healthy_telemetry = simulator.generate_telemetry()

    faulty_telemetry = FaultInjector.inject_missing_telemetry(
        healthy_telemetry
    )

    print("\n===== MISSING TELEMETRY SCENARIO =====")

    for reading in faulty_telemetry.readings:
        print(
            f"{reading.layer}: "
            f"{reading.value} {reading.unit} "
            f"[{reading.status}]"
        )

    print("\n===== OTTRUMAI AI DIAGNOSIS =====")

    result = diagnose(
        faulty_telemetry.readings,
        simulator.system
    )

    print(result)


if __name__ == "__main__":
    run_api_scaling_scenario()
    run_sensor_failure_scenario()
    run_unit_mismatch_scenario()
    run_missing_telemetry_scenario()