SEVERITY_RULES = {
    "telemetry_failure": {
        "severity": "critical",
        "priority": 1
    },

    "missing_telemetry": {
        "severity": "high",
        "priority": 2
    },

    "stale_telemetry": {
        "severity": "high",
        "priority": 2
    },

    "value_divergence": {
        "severity": "high",
        "priority": 2
    },

    "unit_mismatch": {
        "severity": "medium",
        "priority": 3
    },

    "missing_timestamp": {
        "severity": "medium",
        "priority": 3
    },

    "invalid_timestamp": {
        "severity": "medium",
        "priority": 3
    },

    "future_timestamp": {
        "severity": "medium",
        "priority": 3
    }
}


def prioritize_faults(faults):

    for fault in faults:

        fault_type = fault["fault_type"]

        rules = SEVERITY_RULES.get(
            fault_type,
            {
                "severity": "unknown",
                "priority": 99
            }
        )

        fault["severity"] = rules["severity"]
        fault["priority"] = rules["priority"]

    return sorted(
        faults,
        key=lambda fault: fault["priority"]
    )