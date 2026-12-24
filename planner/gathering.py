"""Generic reusable student information-gathering component."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from planner.models import PlanStatus

_AMBIGUOUS_TOKENS = {"", "?", "-", "n/a", "na", "belum tahu", "tidak tahu", "entah"}


class FieldSpec(BaseModel):
    """Schema describing one candidate information field to collect."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    question: str = Field(min_length=1)
    required: bool = False
    verified_requirement: bool = False
    validator: Callable[[Any], Any] | None = Field(default=None, exclude=True)


class GatheringResult(BaseModel):
    """Structured outcome of a single information-gathering turn."""

    status: PlanStatus
    collected: dict[str, Any] = Field(default_factory=dict)
    missing_required: list[str] = Field(default_factory=list)
    unknown_optional: list[str] = Field(default_factory=list)
    invalid_fields: dict[str, str] = Field(default_factory=dict)
    questions: list[str] = Field(default_factory=list)
    is_complete: bool = False


def _is_ambiguous(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and value.strip().lower() in _AMBIGUOUS_TOKENS:
        return True
    if isinstance(value, (list, tuple, set)) and len(value) == 0:
        return True
    return False


def gather_information(
    goal: str,
    specs: list[FieldSpec],
    *,
    new_answers: dict[str, Any] | None = None,
    existing_context: dict[str, Any] | None = None,
) -> GatheringResult:
    """Merge validated partial answers into ``existing_context`` and compute missing fields."""
    del goal  # Reserved for future context-aware prompting; deterministic here.
    collected = dict(existing_context or {})
    invalid_fields: dict[str, str] = {}
    spec_by_name = {s.name: s for s in specs}

    for key, raw_value in (new_answers or {}).items():
        spec = spec_by_name.get(key)
        if spec is None or _is_ambiguous(raw_value):
            continue
        if spec.validator is not None:
            try:
                value = spec.validator(raw_value)
            except (TypeError, ValueError) as exc:
                invalid_fields[key] = str(exc)
                continue
        else:
            value = raw_value.strip() if isinstance(raw_value, str) else raw_value
        collected[key] = value

    missing_required: list[str] = []
    unknown_optional: list[str] = []
    questions: list[str] = []

    for spec in specs:
        if spec.name in invalid_fields:
            if spec.required:
                missing_required.append(spec.name)
            questions.append(
                f"Nilai untuk '{spec.name}' belum valid ({invalid_fields[spec.name]}). {spec.question}"
            )
            continue
        if spec.name not in collected or _is_ambiguous(collected[spec.name]):
            if spec.required:
                missing_required.append(spec.name)
                questions.append(spec.question)
            else:
                unknown_optional.append(spec.name)

    is_complete = not missing_required and not invalid_fields
    status = PlanStatus.READY_FOR_ANALYSIS if is_complete else PlanStatus.COLLECTING_INFORMATION
    return GatheringResult(
        status=status,
        collected=collected,
        missing_required=missing_required,
        unknown_optional=unknown_optional,
        invalid_fields=invalid_fields,
        questions=questions,
        is_complete=is_complete,
    )
