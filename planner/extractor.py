"""Conservative Gemini-backed extraction of candidate KP context fields."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from planner.intent import is_kp_planner_activation
from tany.logging_utils import get_logger

log = get_logger(__name__)

_EXTRACTION_PROMPT = """Kamu mengekstrak informasi awal mahasiswa untuk persiapan Kerja Praktik (KP) HANYA dari pesan terbaru pengguna.

Aturan ketat:
1. Ekstrak HANYA fakta yang disebutkan secara eksplisit oleh pengguna. Jangan pernah mengarang atau menebak nilai yang tidak ada.
2. Untuk `target_start_date`, isi HANYA jika pengguna menyebutkan tanggal lengkap yang pasti (format YYYY-MM-DD).
3. Jika pengguna menyebut waktu yang tidak pasti atau relatif (mis. "sekitar Februari 2027", "bulan depan", "awal tahun"), JANGAN isi `target_start_date`; masukkan ungkapan aslinya ke `unresolved_expressions` dengan kunci `"target_start_date"`.
4. Biarkan field bernilai null jika tidak disebutkan atau ambigu.
5. Jangan pernah memperlakukan pertanyaan atau jawaban asisten sebagai fakta pengguna."""


class KPExtractionPayload(BaseModel):
    """Structured extraction output; every field is optional."""

    program_study: str | None = None
    current_semester: int | None = None
    completed_sks: int | None = None
    gpa: float | None = None
    prerequisite_courses: list[str] | None = None
    target_start_date: str | None = None
    target_duration: str | None = None
    internship_location: str | None = None
    prospective_company: str | None = None
    unresolved_expressions: dict[str, str] = Field(default_factory=dict)


def extract_kp_fields(
    user_message: str,
    llm_factory: Callable[[float], object],
) -> tuple[dict[str, Any], dict[str, str]]:
    """Extract explicit KP context fields from a single user message.

    Returns ``(extracted_answers, unresolved_expressions)``. Fails safely to
    ``({}, {})`` if the LLM call fails.
    """
    if not user_message or not user_message.strip():
        return {}, {}
    try:
        model = llm_factory(0.0).with_structured_output(KPExtractionPayload)
        result = model.invoke(
            [
                SystemMessage(_EXTRACTION_PROMPT),
                HumanMessage(user_message),
            ]
        )
        if not isinstance(result, KPExtractionPayload):
            result = KPExtractionPayload.model_validate(result)
        data = result.model_dump(exclude_none=True)
        unresolved = dict(data.pop("unresolved_expressions", {}))
        return data, unresolved
    except Exception:
        log.warning(
            "kp_extraction_failed",
            extra={"event": "kp_extraction_failed"},
            exc_info=True,
        )
        return {}, {}
