"""Publish healthy or fault-injected virtual IoT telemetry over MQTT."""

import argparse
import json
import math
import signal
import threading
import time
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import paho.mqtt.client as mqtt

PIPELINE_LAYERS = ("sensor", "esp32", "mqtt", "api", "database", "frontend")
SCENARIOS = (
    "healthy",
    "sensor_failure",
    "device_failure",
    "stale_telemetry",
    "value_divergence",
    "unit_mismatch",
    "packet_loss",
    "multiple_faults",
    "duplicate_message",
    "malformed_message",
)


def build_messages(
    system: str,
    value: float = 24.0,
    scenario: str = "healthy",
    device_id: str = "virtual-esp32-01",
    layers: list[str] | None = None,
    fault_layer: str = "api",
    fault_multiplier: float = 10.0,
    stale_seconds: float = 15.0,
    now: datetime | None = None,
) -> list[dict]:
    """Build one timestamped batch for a virtual component pipeline."""
    if scenario not in SCENARIOS:
        raise ValueError(f"Unknown scenario: {scenario}")
    if not system.strip():
        raise ValueError("system must not be blank")
    if not math.isfinite(value):
        raise ValueError("value must be finite")
    if not math.isfinite(fault_multiplier) or fault_multiplier <= 0:
        raise ValueError("fault_multiplier must be finite and greater than zero")
    if not math.isfinite(stale_seconds) or stale_seconds <= 0:
        raise ValueError("stale_seconds must be finite and greater than zero")

    if layers is None:
        layers = list(PIPELINE_LAYERS)
    if not layers or any(not layer.strip() for layer in layers):
        raise ValueError("layers must contain at least one non-blank component")
    if len(set(layers)) != len(layers):
        raise ValueError("layers must not contain duplicates")

    required_layer = {
        "sensor_failure": "sensor",
        "device_failure": "esp32",
    }.get(scenario)
    if required_layer and required_layer not in layers:
        raise ValueError(f"{scenario} requires the '{required_layer}' layer")

    targeted = {
        "stale_telemetry", "value_divergence", "unit_mismatch", "packet_loss"
    }
    if scenario in targeted and fault_layer not in layers:
        raise ValueError(f"fault layer '{fault_layer}' is not in the simulated layers")
    if scenario == "packet_loss" and len(layers) == 1:
        raise ValueError("packet_loss cannot omit the only simulated layer")
    if scenario == "multiple_faults":
        required = {"sensor", "api", "database", "frontend"}
        if not required.issubset(layers):
            raise ValueError(
                "multiple_faults requires sensor, api, database, and frontend layers"
            )

    observed_at = now or datetime.now(timezone.utc)
    if observed_at.tzinfo is None:
        raise ValueError("now must be timezone-aware")

    messages = []
    for layer in layers:
        if scenario == "packet_loss" and layer == fault_layer:
            continue

        reading_value = value
        unit = "C"
        status = "ok"
        timestamp = observed_at

        if scenario == "sensor_failure" and layer == "sensor":
            status = "error"
        elif scenario == "device_failure" and layer == "esp32":
            status = "error"
        elif scenario == "stale_telemetry" and layer == fault_layer:
            timestamp -= timedelta(seconds=stale_seconds)
        elif scenario == "value_divergence" and layer == fault_layer:
            reading_value *= fault_multiplier
        elif scenario == "unit_mismatch" and layer == fault_layer:
            unit = "F"
        elif scenario == "multiple_faults":
            if layer == "sensor":
                status = "error"
            elif layer == "api":
                timestamp -= timedelta(seconds=stale_seconds)
            elif layer in {"database", "frontend"}:
                reading_value *= fault_multiplier

        messages.append({
            "message_id": str(uuid4()),
            "system": system.strip(),
            "device_id": device_id,
            "sensor_type": "temperature",
            "reading": {
                "layer": layer,
                "value": reading_value,
                "unit": unit,
                "timestamp": timestamp.isoformat(),
                "status": status,
            },
        })
    return messages


def encode_publications(messages: list[dict], scenario: str) -> list[bytes]:
    """Encode a batch, including deliberate malformed and duplicate delivery."""
    if scenario == "malformed_message":
        return [b'{"message_id":']
    payloads = [
        json.dumps(message, allow_nan=False, separators=(",", ":")).encode("utf-8")
        for message in messages
    ]
    if scenario == "duplicate_message":
        if not payloads:
            return []
        # Model one transport-level duplicate without duplicating the entire
        # pipeline batch. This keeps the scenario focused on message deduplication.
        return [payloads[0], payloads[0]]
    return payloads


def _positive_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("must be a finite number greater than zero")
    return number


def _finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise argparse.ArgumentTypeError("must be a finite number")
    return number


def _parse_layers(value: str) -> list[str]:
    layers = [item.strip() for item in value.split(",")]
    if not layers or any(not layer for layer in layers):
        raise argparse.ArgumentTypeError("provide comma-separated non-blank layers")
    if len(set(layers)) != len(layers):
        raise argparse.ArgumentTypeError("layers must not contain duplicates")
    return layers


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="localhost", help="MQTT broker host")
    parser.add_argument("--port", type=int, default=1883, help="MQTT broker port")
    parser.add_argument("--topic", default="ottrumai/telemetry")
    parser.add_argument("--system", default="OttrumaiAI_Test")
    parser.add_argument("--device-id", default="virtual-esp32-01")
    parser.add_argument("--interval", type=_positive_float, default=2.0)
    parser.add_argument("--value", type=_finite_float, default=24.0)
    parser.add_argument("--scenario", choices=SCENARIOS, default="healthy")
    parser.add_argument(
        "--layers",
        type=_parse_layers,
        help="comma-separated component layers; all scenarios default to the full pipeline",
    )
    parser.add_argument("--fault-layer", default="api")
    parser.add_argument("--fault-multiplier", type=_positive_float, default=10.0)
    parser.add_argument("--stale-seconds", type=_positive_float, default=15.0)
    parser.add_argument(
        "--once", action="store_true", help="publish one batch and exit"
    )
    return parser.parse_args(argv)


def main(argv=None) -> None:
    args = parse_args(argv)
    # Validate scenario options before opening the broker connection.
    build_messages(
        system=args.system,
        value=args.value,
        scenario=args.scenario,
        device_id=args.device_id,
        layers=args.layers,
        fault_layer=args.fault_layer,
        fault_multiplier=args.fault_multiplier,
        stale_seconds=args.stale_seconds,
    )
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"virtual-esp32-{uuid4().hex[:8]}",
        protocol=mqtt.MQTTv311,
    )
    client.connect(args.host, args.port, keepalive=30)
    client.loop_start()

    stop_event = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop_event.set())
    signal.signal(signal.SIGTERM, lambda *_: stop_event.set())

    try:
        while not stop_event.is_set():
            messages = build_messages(
                system=args.system,
                value=args.value,
                scenario=args.scenario,
                device_id=args.device_id,
                layers=args.layers,
                fault_layer=args.fault_layer,
                fault_multiplier=args.fault_multiplier,
                stale_seconds=args.stale_seconds,
            )
            for payload in encode_publications(messages, args.scenario):
                result = client.publish(args.topic, payload, qos=1)
                result.wait_for_publish(timeout=10)
                if not result.is_published():
                    raise TimeoutError("MQTT publish did not complete within 10 seconds")
            print(
                f"Published scenario={args.scenario} messages={len(messages)} "
                f"system={args.system} device_id={args.device_id}",
                flush=True,
            )
            if args.once:
                break
            stop_event.wait(args.interval)
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
