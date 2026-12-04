from fastapi import FastAPI

from models.telemetry import TelemetryData
from models.system import SystemDefinition
from models.diagnostics import DiagnosticRequest

from diagnostics.engine import diagnose
from diagnostics.graph import build_graph
from models.code_analysis import CodeAnalysisRequest
from diagnostics.code_analyzer import analyze_source_files
from models.unified_diagnostics import UnifiedDiagnosticRequest
from diagnostics.unified import run_unified_diagnosis


app = FastAPI(
    title="OorAI Diagnostic Engine",
    description="Cross-layer diagnostics for connected systems",
    version="0.4.0"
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
