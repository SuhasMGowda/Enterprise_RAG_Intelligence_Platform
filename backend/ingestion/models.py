from pydantic import BaseModel, Field, field_validator

from backend.security.roles import VALID_ROLES, VALID_SENSITIVITY, VALID_SOURCE_TYPES


class SourceMetadata(BaseModel):
    source_id: str = Field(min_length=3, max_length=120, pattern=r"^[a-z0-9][a-z0-9_\-]*$")
    title: str = Field(min_length=3, max_length=240)
    path: str = Field(min_length=3, max_length=500)
    department: str = Field(min_length=2, max_length=80)
    sensitivity: str
    allowed_roles: list[str] = Field(min_length=1)
    source_type: str
    scenario: str = Field(min_length=3, max_length=120)

    @field_validator("allowed_roles")
    @classmethod
    def validate_allowed_roles(cls, value: list[str]) -> list[str]:
        unique_roles = sorted(set(value))
        unknown = set(unique_roles) - VALID_ROLES
        if unknown:
            raise ValueError(f"unknown allowed_roles: {sorted(unknown)}")
        return unique_roles

    @field_validator("sensitivity")
    @classmethod
    def validate_sensitivity(cls, value: str) -> str:
        if value not in VALID_SENSITIVITY:
            raise ValueError(f"unsupported sensitivity: {value}")
        return value

    @field_validator("source_type")
    @classmethod
    def validate_source_type(cls, value: str) -> str:
        if value not in VALID_SOURCE_TYPES:
            raise ValueError(f"unsupported source_type: {value}")
        return value


class IngestedChunk(BaseModel):
    chunk_id: str
    source_id: str
    citation_id: str
    text: str = Field(min_length=1)
    ordinal: int
    char_start: int
    char_end: int
    department: str
    sensitivity: str
    allowed_roles: list[str] = Field(min_length=1)
    source_type: str
    raw_path: str
    title: str


class IngestionReport(BaseModel):
    sources_indexed: int
    chunks_indexed: int
    rejected_sources: list[str]
