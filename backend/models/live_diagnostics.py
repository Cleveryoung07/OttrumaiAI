from pydantic import BaseModel, Field

from models.system import SystemDefinition
from models.code_analysis import SourceFile

class LiveUnifiedDiagnosticRequest(BaseModel):
    """System context for diagnosing the most recently buffered MQTT data."""

    system_definition: SystemDefinition
    sensor_type: str = Field(min_length=1, max_length=100)
    source_files: list[SourceFile] = Field(default_factory=list, max_length=100)
