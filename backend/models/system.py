from pydantic import BaseModel
from typing import List


class Component(BaseModel):
    id: str
    type: str
    telemetry_expected: bool = False


class Connection(BaseModel):
    source: str
    target: str


class SystemDefinition(BaseModel):
    system: str
    components: List[Component]
    connections: List[Connection]
