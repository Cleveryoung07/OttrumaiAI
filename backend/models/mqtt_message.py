from math import isfinite

from pydantic import BaseModel, ConfigDict, Field, field_validator

from models.telemetry import Reading

class MqttTelemetryMessage(BaseModel):
    """One idempotent, validated telemetry packet from an MQTT device."""

    model_config = ConfigDict(extra="forbid")

    message_id: str = Field(min_length=1, max_length=128)
    system: str = Field(min_length=1, max_length=200)
    device_id: str = Field(default="default-device", min_length=1, max_length=128)
    sensor_type: str = Field(min_length=1, max_length=100)
    reading: Reading

    @field_validator("message_id", "system", "device_id", "sensor_type")
    @classmethod
    def reject_whitespace_only(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value.strip()

    @field_validator("reading", mode="before")
    @classmethod
    def reject_unknown_reading_fields(cls, value):
        if isinstance(value, dict):
            allowed = {"layer", "value", "unit", "timestamp", "status"}
            unknown = set(value) - allowed
            if unknown:
                raise ValueError(f"unknown reading fields: {sorted(unknown)}")
        return value

    @field_validator("reading")
    @classmethod
    def require_aware_finite_reading(cls, reading: Reading) -> Reading:
        if reading.timestamp is None or reading.timestamp.tzinfo is None:
            raise ValueError("reading timestamp must include a timezone")
        if reading.value is not None and not isfinite(reading.value):
            raise ValueError("reading value must be finite")
        if not reading.layer.strip() or len(reading.layer) > 100:
            raise ValueError("reading layer must contain 1 to 100 characters")
        if reading.unit is not None and len(reading.unit) > 32:
            raise ValueError("reading unit must not exceed 32 characters")
        if not reading.status.strip() or len(reading.status) > 32:
            raise ValueError("reading status must contain 1 to 32 characters")
        return reading.model_copy(update={
            "layer": reading.layer.strip(),
            "status": reading.status.strip(),
        })
