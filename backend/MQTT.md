# Live MQTT telemetry

The API subscribes to MQTT during FastAPI startup. It reconnects through Paho's
network loop, keeps a bounded in-memory buffer, and continues to serve the
existing diagnostic routes if the broker is unavailable.

## Run locally

Install the backend dependencies and start a broker such as Mosquitto in one
terminal. In another terminal, start the API from `backend`:

```powershell
python -m pip install -r requirements.txt
uvicorn main:app --reload
```

Publish virtual ESP32 temperature readings from a third terminal:

```powershell
python simulator/mqtt_device_simulator.py --system OttrumaiAI_Test
```

The publisher sends to `ottrumai/telemetry` every two seconds. Override the
broker host, port, topic, system, interval, or value with the simulator's
command-line options. The API's broker settings use `MQTT_HOST`, `MQTT_PORT`,
`MQTT_TOPIC`, and `MQTT_CLIENT_ID`; `MQTT_BUFFER_CAPACITY` sets the retained
message limit (default `1000`).

## Simulate faults

Healthy mode publishes the ESP32 layer. Fault modes default to one full
`sensor -> esp32 -> mqtt -> api -> database -> frontend` observation so the
existing diagnosis engine can compare layers. Use `--once` for one batch, and
use a new `--system` value for each scenario when you want to isolate old
buffered readings.

| Scenario | What it simulates |
| --- | --- |
| `sensor_failure` | Sensor reports `status: error`. |
| `device_failure` | ESP32 reports `status: error`. |
| `stale_telemetry` | Selected layer has an old timestamp. |
| `value_divergence` | Selected layer's value is multiplied. |
| `unit_mismatch` | Selected layer reports Fahrenheit while others report Celsius. |
| `packet_loss` | Selected layer is omitted from the batch. |
| `multiple_faults` | Sensor error, stale API reading, and downstream value corruption. |
| `duplicate_message` | The same message ID and payload are published twice. |
| `malformed_message` | Invalid JSON is published to exercise rejection counters. |

Examples:

```powershell
python simulator/mqtt_device_simulator.py --system demo_sensor_failure --scenario sensor_failure --once
python simulator/mqtt_device_simulator.py --system demo_stale --scenario stale_telemetry --fault-layer api --stale-seconds 20 --once
python simulator/mqtt_device_simulator.py --system demo_corruption --scenario value_divergence --fault-layer api --fault-multiplier 10 --once
python simulator/mqtt_device_simulator.py --system demo_loss --scenario packet_loss --fault-layer mqtt --once
python simulator/mqtt_device_simulator.py --system demo_duplicates --scenario duplicate_message --once
python simulator/mqtt_device_simulator.py --system demo_bad_json --scenario malformed_message --once
```

Use `--layers sensor,esp32,mqtt,api,database,frontend` to choose the simulated
pipeline explicitly. `--help` lists every scenario and option. For all
valid-message fault scenarios, submit the same six components and connections
in the `/diagnose/live` request. The one-layer example below is for healthy
ESP32 mode.

## Inspect and diagnose

- `GET /telemetry/live` returns broker connection state, buffer counters, and
  up to 100 recent messages by default. Set `?limit=1` through `?limit=1000`
  to choose the response size.
- `POST /diagnose/live` runs the existing unified diagnosis on the latest
  buffered reading per component for the requested system and sensor type.

Example request body for `/diagnose/live`:

```json
{
  "system_definition": {
    "system": "OttrumaiAI_Test",
    "components": [
      {"id": "esp32", "type": "microcontroller"}
    ],
    "connections": []
  },
  "sensor_type": "temperature",
  "source_files": []
}
```

Each MQTT message must contain a unique `message_id`, `system`, `sensor_type`,
and one `reading` with `layer`, optional numeric `value` and `unit`, a timezone
aware ISO timestamp, and `status`. Extra fields, non-finite values, malformed
JSON, and payloads over 64 KiB are rejected and counted. Repeated IDs from the
same system are ignored. Buffer contents and deduplication history are
in-memory only and are cleared when the API process restarts.

Run the backend tests from this directory with:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
```
