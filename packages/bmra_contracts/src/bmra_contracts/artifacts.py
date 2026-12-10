"""Versioned exchange identity, without assuming shared storage or authorization."""

from uuid import UUID

from pydantic import BaseModel, Field


class ArtifactReference(BaseModel):
    schema_version: str = Field(pattern=r"^1\.[0-9]+$")
    source_application: str = Field(min_length=1)
    artifact_id: UUID
    source_revision_id: UUID | None = None
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
