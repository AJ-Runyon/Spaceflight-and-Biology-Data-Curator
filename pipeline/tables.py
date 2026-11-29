from datetime import date, datetime, timezone
from typing import Any, Optional
from pydantic import BaseModel, Field, field_validator

class MissionRecordSchema(BaseModel):
    mission_id: Optional[str] = None
    mission_name: Optional[str] = None
    mission_start_date: Optional[date] = None
    mission_end_date: Optional[date] = None
    vehicle: Optional[str] = None
    contacts: list[str] = Field(default_factory=list)
    associated_payloads: list[str] = Field(default_factory=list)
    associated_studies: list[str] = Field(default_factory=list)
    description: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Converts empty/whitespace strings ("", "   ", "null", "N/A") to None across all fields
    @field_validator("*", mode="before")
    @classmethod
    def empty_str_to_none(cls, v: Any) -> Any:
        if isinstance(v, str):
            cleaned = v.strip()
            if cleaned == "" or cleaned.lower() in {"null", "none", "nan", "n/a"}:
                return None
            return cleaned
        return v

    # Ensures missing/None list fields become [] and split delimited strings if coming from CSV
    @field_validator("contacts", "associated_payloads", "associated_studies", mode="before")
    @classmethod
    def normalize_lists(cls, v: Any) -> list[str]:
        if v is None:
            return []
        if isinstance(v, str):
            # Handles semicolon- or comma-separated tabular cells (e.g., "Alice; Bob")
            return [item.strip() for item in v.split(";") if item.strip()]
        return v

    # Strictly enforce ISO 8601 format (YYYY-MM-DD) for dates
    @field_validator("mission_start_date", "mission_end_date", mode="before")
    @classmethod
    def enforce_iso_date(cls, v: Any) -> Optional[date]:
        if v is None or isinstance(v, date):
            return v
        if isinstance(v, str):
            # date.fromisoformat() rejects non-ISO strings like "11/29/2026"
            return date.fromisoformat(v)
        raise ValueError(f"Invalid ISO date format: {v}")
