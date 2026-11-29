from datetime import datetime, timezone
from typing import Optional, List

from pydantic import BaseModel, Field


class EvidenceItem(BaseModel):
    layer: str
    value: Optional[float] = None
    unit: Optional[str] = None
    status: str = "ok"
    observed_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    description: Optional[str] = None


class DiagnosticEvidence(BaseModel):
    fault_type: str
    source_layer: Optional[str] = None
    target_layer: Optional[str] = None
    expected_value: Optional[float] = None
    observed_value: Optional[float] = None
    unit: Optional[str] = None
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: List[EvidenceItem] = Field(default_factory=list)
    explanation: str
    limitations: List[str] = Field(default_factory=list)