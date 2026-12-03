from pydantic import BaseModel, Field

from models.system import SystemDefinition
from models.telemetry import TelemetryData


class DiagnosticRequest(BaseModel):
    system_definition: SystemDefinition
    telemetry: TelemetryData
    historical_snapshots: list[TelemetryData] = Field(default_factory=list)
