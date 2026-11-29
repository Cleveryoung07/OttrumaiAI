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


if __name__ == "__main__":
    run_api_scaling_scenario()