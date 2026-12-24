"""Kerja Praktik (KP) workflow registration (first implemented workflow)."""

from __future__ import annotations

from planner.extractor import extract_kp_fields
from planner.intent import _ACTIVATION_PHRASES
from planner.kp_context import KP_FIELD_SPECS
from planner.workflows.base import WorkflowDefinition

KP_WORKFLOW = WorkflowDefinition(
    workflow_id="kp",
    display_name="Kerja Praktik (KP)",
    description="Pengumpulan informasi awal mahasiswa untuk persiapan Kerja Praktik.",
    category="academic_procedure",
    activation_phrases=tuple(_ACTIVATION_PHRASES),
    field_specs=KP_FIELD_SPECS,
    extractor=extract_kp_fields,
    available=True,
    metadata={"stage": "information_gathering_only"},
)
