"""Generic workflow definition contract (zero KP-specific fields)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from planner.gathering import FieldSpec

ExtractorFn = Callable[
    [str, Callable[[float], object]],
    tuple[dict[str, Any], dict[str, str]],
]


@dataclass(frozen=True)
class WorkflowDefinition:
    """Metadata and hooks for one registered academic workflow."""

    workflow_id: str
    display_name: str
    description: str
    category: str
    activation_phrases: tuple[str, ...]
    field_specs: list[FieldSpec]
    extractor: ExtractorFn
    available: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)
