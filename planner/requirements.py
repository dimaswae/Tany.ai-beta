"""Workflow-independent academic requirement model and provenance validation."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RequirementType(str, Enum):
    ELIGIBILITY = "eligibility"
    DOCUMENT = "document"
    PROCEDURE = "procedure"
    DEADLINE = "deadline"
    DURATION = "duration"
    ASSESSMENT = "assessment"
    SERVICE = "service"
    OTHER = "other"


class VerificationStatus(str, Enum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    CONFLICTING = "conflicting"
    OUTDATED = "outdated"


class RequirementClassification(str, Enum):
    MANDATORY = "mandatory"
    OPTIONAL = "optional"
    CONDITIONAL = "conditional"


class Requirement(BaseModel):
    """Structured academic requirement or requirement candidate with provenance."""

    model_config = ConfigDict(frozen=True)

    requirement_id: str = Field(min_length=1)
    workflow_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    requirement_type: RequirementType
    verification_status: VerificationStatus
    classification: RequirementClassification
    applicable_conditions: list[str] = Field(default_factory=list)
    evidence_source: str | None = None
    document_id: str | None = None
    document_title: str | None = None
    page_number: int | None = Field(default=None, ge=1)
    original_excerpt: str | None = None
    notes: str = ""

    @model_validator(mode="after")
    def _validate_classification(self) -> "Requirement":
        if (
            self.classification == RequirementClassification.MANDATORY
            and self.verification_status != VerificationStatus.VERIFIED
        ):
            raise ValueError("Only verified requirements can be mandatory.")
        if self.classification == RequirementClassification.CONDITIONAL and not any(
            c.strip() for c in self.applicable_conditions
        ):
            raise ValueError("Conditional requirements need applicable_conditions.")
        if self.verification_status == VerificationStatus.VERIFIED:
            required = {
                "evidence_source": self.evidence_source,
                "document_id": self.document_id,
                "document_title": self.document_title,
                "original_excerpt": self.original_excerpt,
            }
            missing = [k for k, v in required.items() if not (v and str(v).strip())]
            if self.page_number is None:
                missing.append("page_number")
            if missing:
                raise ValueError(
                    "Verified requirement missing provenance: " + ", ".join(missing)
                )
        return self


def _norm(text: str) -> str:
    return " ".join(text.casefold().split())


def validate_requirement_provenance(requirement: Requirement, gudang: Any) -> list[str]:
    """Check document, page, title, and excerpt against the indexed knowledge base."""
    if requirement.verification_status != VerificationStatus.VERIFIED and not (
        requirement.document_id or requirement.page_number or requirement.original_excerpt
    ):
        return []

    errors: list[str] = []
    if not requirement.document_id:
        return ["missing_document_id"]
    entry = gudang.resolve_document(requirement.document_id)
    if entry is None:
        return ["invalid_document_reference"]
    if requirement.document_title != entry.get("title"):
        errors.append("document_title_mismatch")
    if requirement.page_number is None:
        return errors + ["missing_page_number"]
    page = gudang.baca_halaman(requirement.document_id, requirement.page_number)
    if page is None:
        return errors + ["invalid_page_reference"]
    excerpt = requirement.original_excerpt or ""
    if not excerpt.strip() or _norm(excerpt) not in _norm(page.get("teks", "")):
        errors.append("excerpt_not_found_on_page")
    return errors
