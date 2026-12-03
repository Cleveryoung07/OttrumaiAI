import requests
from datetime import datetime, timezone

# Generate a fresh timestamp whenever the test runs
timestamp = datetime.now(timezone.utc).isoformat()

# Define the system architecture
payload = {
    "system_definition": {
        "system": "OttrumaiAI_Test",
        "components": [
            {"id": "sensor", "type": "sensor"},
            {"id": "esp32", "type": "microcontroller"},
            {"id": "mqtt", "type": "messaging"},
            {"id": "api", "type": "backend"},
            {"id": "database", "type": "database"},
            {"id": "frontend", "type": "frontend"}
        ],
        "connections": [
            {"source": "sensor", "target": "esp32"},
            {"source": "esp32", "target": "mqtt"},
            {"source": "mqtt", "target": "api"},
            {"source": "api", "target": "database"},
            {"source": "database", "target": "frontend"}
        ]
    },

    # Simulated telemetry readings
    "telemetry": {
        "system": "OttrumaiAI_Test",
        "sensor_type": "temperature",
        "readings": [
            {
                "layer": layer,
                "value": value,
                "unit": "C",
                "timestamp": timestamp,
                "status": "ok"
            }
            for layer, value in [
                ("sensor", 84.7),
                ("esp32", 84.7),
                ("mqtt", 84.7),
                ("api", 847.0),
                ("database", 847.0),
                ("frontend", 847.0)
            ]
        ]
    }
}

# Send request to OttrumaiAI
response = requests.post(
    "http://127.0.0.1:8000/diagnose",
    json=payload
)

print("\n===== OTTRUMAI AI API TEST =====")
print("HTTP Status:", response.status_code)
print("Generated Timestamp:", timestamp)

print("\n===== DIAGNOSTIC RESULT =====")

if response.status_code == 200:
    result = response.json()["diagnosis"]

    print("Status:", result["status"])
    print("Fault Count:", result["fault_count"])

    for fault in result["faults"]:
        print("\nFault:", fault["fault_type"])
        print("Layer:", fault["fault_layer"])
        print("Message:", fault["message"])

        if "evidence" in fault:
            print("Evidence:", fault["evidence"])
            print("\n===== ROOT CAUSE ANALYSIS =====")

        rca = result.get("root_cause_analysis")

        if rca:
            print("Status:", rca["status"])
            print("Primary Candidate:", rca["primary_candidate"])
            print("All Candidates:", rca["candidates"])
            print("Confidence:", rca["confidence"])
            print("Limitations:", rca["limitations"])
        else:
            print("RCA report not found!")    
else:
    print(response.text)