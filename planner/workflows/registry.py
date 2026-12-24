"""Generic Workflow Registry and deterministic workflow resolution."""

from __future__ import annotations

from planner.intent import looks_like_question
from planner.workflows.base import WorkflowDefinition

# Recognized unimplemented planning topics (never mapped silently to KP).
_UNIMPLEMENTED_PLANNING_TOPICS = {
    "krs": ("merencanakan krs", "rencana krs", "perencanaan krs", "siapkan krs"),
    "cuti": ("merencanakan cuti", "rencana cuti", "perencanaan cuti", "persiapan cuti"),
    "skripsi": ("merencanakan skripsi", "rencana skripsi", "persiapan skripsi", "persiapan tugas akhir"),
}

_AMBIGUOUS_PLANNING_PHRASES = (
    "lulus tepat waktu",
    "rencana studi",
    "rencana akademik",
    "bantu saya merencanakan kuliah",
)


class WorkflowRegistry:
    """Registry storing available academic workflow definitions."""

    def __init__(self) -> None:
        self._workflows: dict[str, WorkflowDefinition] = {}

    def register(self, workflow: WorkflowDefinition) -> None:
        if workflow.workflow_id in self._workflows:
            raise ValueError(
                f"Workflow '{workflow.workflow_id}' is already registered."
            )
        self._workflows[workflow.workflow_id] = workflow

    def get(self, workflow_id: str) -> WorkflowDefinition | None:
        return self._workflows.get(workflow_id)

    def list_all(self) -> list[WorkflowDefinition]:
        return list(self._workflows.values())

    def is_available(self, workflow_id: str) -> bool:
        wf = self._workflows.get(workflow_id)
        return bool(wf and wf.available)

    def resolve_workflow(self, text: str) -> tuple[str | None, str]:
        """Resolve a user message against registered workflows.

        Returns ``(workflow_id, status)`` where ``status`` is one of:
        - ``"available"``: matched a registered available workflow.
        - ``"unavailable"``: matched a known unimplemented planning topic.
        - ``"ambiguous"``: general planning request without a specific workflow.
        - ``"none"``: not an explicit workflow activation request (route to RAG).
        """
        lowered = (text or "").strip().lower()
        if not lowered:
            return None, "none"

        for wf in self._workflows.values():
            if any(phrase in lowered for phrase in wf.activation_phrases):
                if wf.available:
                    return wf.workflow_id, "available"
                return wf.workflow_id, "unavailable"

        if not looks_like_question(lowered):
            for topic, phrases in _UNIMPLEMENTED_PLANNING_TOPICS.items():
                if any(p in lowered for p in phrases):
                    return topic, "unavailable"
            if any(p in lowered for p in _AMBIGUOUS_PLANNING_PHRASES):
                return None, "ambiguous"

        return None, "none"
