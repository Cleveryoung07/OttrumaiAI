import logging
import os
from datetime import datetime, timezone
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request

from models.system import SystemDefinition
from models.diagnostics import DiagnosticRequest

from diagnostics.engine import diagnose
from diagnostics.graph import build_graph
from models.code_analysis import CodeAnalysisRequest
from diagnostics.code_analyzer import analyze_source_files
from models.unified_diagnostics import UnifiedDiagnosticRequest
from diagnostics.unified import run_unified_diagnosis
from models.live_diagnostics import LiveUnifiedDiagnosticRequest
from mqtt.buffer import TelemetryBuffer
from mqtt.storage import SQLiteTelemetryStore
from mqtt.subscriber import MqttSubscriber

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    capacity = int(os.getenv("MQTT_BUFFER_CAPACITY", "1000"))
    store = SQLiteTelemetryStore()
    buffer = TelemetryBuffer(capacity=capacity, store=store)
    app.state.telemetry_store = store
    subscriber = MqttSubscriber(buffer)
    app.state.telemetry_buffer = buffer
    app.state.mqtt_subscriber = subscriber
    try:
        try:
            subscriber.start()
        except Exception:
            # MQTT availability must not prevent the diagnostic API from starting.
            logger.exception("MQTT subscriber could not start; API remains available")
        yield
    finally:
        subscriber.stop()


app = FastAPI(
    title="OorAI Diagnostic Engine",
    description="Cross-layer diagnostics for connected systems",
    version="0.4.0",
    lifespan=lifespan,
)


@app.get("/")
def root():
    return {
        "name": "OorAI",
        "status": "online",
        "service": "diagnostic-engine",
        "version": "0.4.0"
    }


@app.post("/diagnose")
def run_diagnosis(data: DiagnosticRequest):
    result = diagnose(
        data.telemetry.readings,
        data.system_definition,
        historical_snapshots=data.historical_snapshots
    )
    return {
        "system": data.telemetry.system,
        "sensor_type": data.telemetry.sensor_type,
        "diagnosis": result
    }


@app.post("/system/graph")
def create_system_graph(system: SystemDefinition):
    graph = build_graph(system)
    return {
        "system": system.system,
        "graph": graph
    }


@app.post("/analyze-code")
def analyze_code(data: CodeAnalysisRequest):
    result = analyze_source_files([
        item.model_dump() for item in data.source_files
    ])
    return result


@app.post("/diagnose/unified")
def run_unified_diagnostic(data: UnifiedDiagnosticRequest):
    result = run_unified_diagnosis(
        readings=data.telemetry.readings,
        system=data.system_definition,
        source_files=[item.model_dump() for item in data.source_files],
        historical_snapshots=data.historical_snapshots
    )
    return {
        "system": data.telemetry.system,
        "sensor_type": data.telemetry.sensor_type,
        "diagnosis": result
    }


def _device_presence(device: dict, now: datetime | None = None) -> dict:
    """Distinguish recently reporting devices from historical registry entries."""
    now = now or datetime.now(timezone.utc)
    raw_last_seen = device.get("last_seen")
    if not raw_last_seen:
        age_seconds = None
    else:
        last_seen = datetime.fromisoformat(raw_last_seen)
        # SQLite CURRENT_TIMESTAMP is UTC but has no explicit timezone suffix.
        if last_seen.tzinfo is None:
            last_seen = last_seen.replace(tzinfo=timezone.utc)
        age_seconds = max(0.0, (now - last_seen.astimezone(timezone.utc)).total_seconds())
    ttl_seconds = max(1, int(os.getenv("MQTT_DEVICE_ONLINE_TTL_SECONDS", "10")))
    is_online = age_seconds is not None and age_seconds <= ttl_seconds
    return {
        **device,
        "last_seen_age_seconds": round(age_seconds, 3) if age_seconds is not None else None,
        "presence": "online" if is_online else "offline",
        "is_online": is_online,
    }


@app.get("/telemetry/devices")
def telemetry_devices(request: Request, system: str | None = None):
    devices = request.app.state.telemetry_buffer.devices(system=system)
    return {"devices": [_device_presence(device) for device in devices]}


@app.get("/telemetry/live")
def live_telemetry(request: Request, limit: int = Query(default=100, ge=1, le=1000), system: str | None = None, device_id: str | None = None):
    buffer = request.app.state.telemetry_buffer
    subscriber = request.app.state.mqtt_subscriber
    messages = buffer.snapshot(system=system, device_id=device_id)[-limit:]
    return {
        "mqtt": subscriber.status(),
        "buffer": buffer.stats(),
        "filters": {"system": system, "device_id": device_id},
        "messages": [message.model_dump(mode="json") for message in messages],
    }


@app.post("/diagnose/live")
def diagnose_live(data: LiveUnifiedDiagnosticRequest, request: Request, device_id: str | None = None):
    buffer = request.app.state.telemetry_buffer
    system_name = data.system_definition.system
    devices = buffer.devices(system=system_name)
    if device_id is None and len(devices) > 1:
        raise HTTPException(status_code=409, detail={
            "message": "Multiple devices have telemetry; specify device_id.",
            "available_devices": [item["device_id"] for item in devices],
        })
    selected_device = device_id or (devices[0]["device_id"] if devices else None)
    buffered_messages = buffer.snapshot(system=system_name, device_id=selected_device)
    sensor_type, readings = buffer.latest_readings(system_name, device_id=selected_device)
    if not readings:
        raise HTTPException(
            status_code=503,
            detail=f"No MQTT telemetry is buffered for system '{system_name}'.",
        )
    if data.sensor_type != sensor_type:
        raise HTTPException(
            status_code=409,
            detail=(f"Buffered sensor type is '{sensor_type}', not "
                    f"'{data.sensor_type}'."),
        )
    result = run_unified_diagnosis(
        readings=readings,
        system=data.system_definition,
        source_files=[item.model_dump() for item in data.source_files],
    )
    return {
        "system": system_name,
        "device_id": selected_device,
        "sensor_type": sensor_type,
        "reading_count": len(readings),
        "buffered_message_count": len(buffered_messages),
        "reading_selection": "latest_observation_per_component_for_device",
        "diagnosis": result,
    }


@app.post("/diagnose/fleet")
def diagnose_fleet(data: LiveUnifiedDiagnosticRequest, request: Request):
    """Diagnose each device independently; never combine readings across devices."""
    buffer = request.app.state.telemetry_buffer
    system_name = data.system_definition.system
    devices = buffer.devices(system=system_name)
    if not devices:
        raise HTTPException(
            status_code=503,
            detail=f"No MQTT devices have telemetry for system '{system_name}'.",
        )

    results = []
    for stored_device in devices:
        device = _device_presence(stored_device)
        device_id = device["device_id"]
        if not device["is_online"]:
            results.append({
                "device_id": device_id,
                "status": "offline",
                "presence": "offline",
                "last_seen": device.get("last_seen"),
                "last_seen_age_seconds": device["last_seen_age_seconds"],
                "message_count": device["message_count"],
                "diagnosis": None,
                "message": "No recent telemetry within the configured online window; historical data is retained but not treated as a live fault.",
            })
            continue
        sensor_type, readings = buffer.latest_readings(
            system_name, device_id=device_id
        )
        if not readings:
            continue
        if data.sensor_type != sensor_type:
            results.append({
                "device_id": device_id,
                "status": "sensor_type_conflict",
                "presence": "online",
                "last_seen": device.get("last_seen"),
                "last_seen_age_seconds": device["last_seen_age_seconds"],
                "sensor_type": sensor_type,
                "message": (
                    f"Device reports sensor type '{sensor_type}', not "
                    f"'{data.sensor_type}'."
                ),
                "diagnosis": None,
            })
            continue

        messages = buffer.snapshot(system=system_name, device_id=device_id)
        diagnosis = run_unified_diagnosis(
            readings=readings,
            system=data.system_definition,
            source_files=[item.model_dump() for item in data.source_files],
        )
        telemetry_status = diagnosis.get("telemetry_status")
        quality_status = diagnosis.get("telemetry_quality_status")
        has_anomaly = (
            telemetry_status not in (None, "healthy", "no_findings_detected")
            or quality_status not in (None, "clean", "healthy")
        )
        results.append({
            "device_id": device_id,
            "status": "anomaly_detected" if has_anomaly else "healthy",
            "presence": "online",
            "last_seen": device.get("last_seen"),
            "last_seen_age_seconds": device["last_seen_age_seconds"],
            "sensor_type": sensor_type,
            "reading_count": len(readings),
            "buffered_message_count": len(messages),
            "diagnosis": diagnosis,
        })

    anomaly_count = sum(item["status"] == "anomaly_detected" for item in results)
    healthy_count = sum(item["status"] == "healthy" for item in results)
    conflict_count = sum(item["status"] == "sensor_type_conflict" for item in results)
    offline_count = sum(item["status"] == "offline" for item in results)
    online_count = len(results) - offline_count
    return {
        "system": system_name,
        "device_count": len(devices),
        "online_device_count": online_count,
        "offline_device_count": offline_count,
        "healthy_device_count": healthy_count,
        "anomalous_device_count": anomaly_count,
        "sensor_type_conflict_count": conflict_count,
        "isolation_policy": "independent_device_diagnoses_no_cross_device_evidence",
        "devices": results,
        "limitations": [
            "Each device is diagnosed independently; readings are never compared across devices.",
            "An anomaly identifies an investigation target, not a confirmed physical root cause.",
            "Devices with a different sensor type are reported as conflicts and are not diagnosed against this request.",
            "Offline devices remain in the registry but are excluded from live health/anomaly counts. Online status uses MQTT_DEVICE_ONLINE_TTL_SECONDS (default 10 seconds).",
        ],
    }
