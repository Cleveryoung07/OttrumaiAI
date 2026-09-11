from pydantic import BaseModel

from models.system import SystemDefinition
from models.telemetry import TelemetryData


class DiagnosticRequest(BaseModel):
    system_definition: SystemDefinition
    telemetry: TelemetryData