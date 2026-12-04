from pydantic import Field

from models.diagnostics import DiagnosticRequest
from models.code_analysis import SourceFile


class UnifiedDiagnosticRequest(DiagnosticRequest):
    source_files: list[SourceFile] = Field(default_factory=list)
