"""Provenance-gated dynamic WorkflowSpec generator (Milestone 5.3).

The LLM proposes declarative data only. Deterministic validation and the
existing Gudang provenance check decide whether any claim stays verified.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Mapping
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ValidationError

from planner.requirements import (
    Requirement,
    RequirementClassification,
    VerificationStatus,
    validate_requirement_provenance,
)
from planner.workflow_candidate import CandidateStatus, WorkflowCandidate
from planner.workflow_compiler import compile_workflow_spec
from planner.workflow_spec import RequirementDef, WorkflowSpec
from tany.logging_utils import get_logger

log = get_logger(__name__)

_GENERATION_PROMPT = """Kamu merancang WorkflowSpec akademik deklaratif dalam bahasa Indonesia.

Keluarkan HANYA data yang sesuai skema WorkflowSpec (JSON terstruktur). Jangan pernah
menghasilkan kode Python, callable, import, modul, atau instruksi eksekusi.

Aturan provenance yang wajib dipatuhi:
1. Gunakan HANYA pengetahuan resmi yang diberikan di bawah sebagai sumber fakta.
2. Requirement berstatus `verified` hanya boleh dibuat jika kutipan (`original_excerpt`)
   benar-benar ada pada halaman dokumen yang diberikan, dengan document_id,
   document_title, page_number, dan evidence_source yang sesuai metadata sumber.
3. Jangan mengarang ambang angka, deadline, persyaratan, prosedur, nomor halaman,
   atau referensi dokumen. Jika bukti resmi tidak ada/ber tentangan/tidak lengkap,
   buat `policy_gaps` atau requirement `unverified` yang bersifat opsional (bukan mandatory).
4. Requirement yang tidak didukung bukti harus `verification_status="unverified"` dan
   `classification="optional"`; jangan memberi citation pada task untuk requirement itu.
5. `source_citations` task harus persis "{document_title} hlm. {page_number}" dari
   requirement verified yang ditautkan task tersebut.
6. Sertakan field yang perlu dikumpulkan dari mahasiswa, aturan penilaian deterministik,
   policy gap yang belum terselesaikan, dan task yang dipicu oleh kondisi requirement/assessment.
7. Jangan menandai workflow sebagai siap; ini hanya kandidat yang menunggu persetujuan manusia.
"""


def _norm(text: str) -> str:
    return " ".join((text or "").casefold().split())


def _source_label(chunk: Mapping[str, Any], index: int) -> str:
    doc_id = chunk.get("doc_id") or chunk.get("document_id") or chunk.get("doc_hash")
    title = chunk.get("judul") or chunk.get("title")
    page = chunk.get("halaman") if chunk.get("halaman") is not None else chunk.get("page")
    source = chunk.get("sumber") or chunk.get("source")
    parts = [str(part) for part in (doc_id, title, page, source) if part]
    return f"[S{index}] " + " | ".join(parts) if parts else f"[S{index}]"


def _format_knowledge(knowledge: list[Any]) -> str:
    lines: list[str] = []
    for index, chunk in enumerate(knowledge, start=1):
        if not isinstance(chunk, Mapping):
            continue
        text = str(chunk.get("teks") or chunk.get("text") or "").strip()
        lines.append(f"{_source_label(chunk, index)}\n{text[:4000]}")
    return "\n\n".join(lines)


def _knowledge_supports(
    requirement: RequirementDef, knowledge: list[Any]
) -> bool:
    excerpt = _norm(requirement.original_excerpt or "")
    if not excerpt:
        return False
    for chunk in knowledge:
        if not isinstance(chunk, Mapping):
            continue
        text = _norm(str(chunk.get("teks") or chunk.get("text") or ""))
        if excerpt not in text:
            continue
        page = chunk.get("halaman")
        if page is None:
            page = chunk.get("page")
        if page is not None and requirement.page_number is not None:
            try:
                if int(page) != int(requirement.page_number):
                    continue
            except (TypeError, ValueError):
                continue
        chunk_doc_id = chunk.get("doc_id") or chunk.get("document_id")
        if chunk_doc_id and requirement.document_id:
            if str(chunk_doc_id).strip() != str(requirement.document_id).strip():
                continue
        chunk_title = chunk.get("judul") or chunk.get("title")
        if chunk_title and requirement.document_title:
            if _norm(str(chunk_title)) != _norm(requirement.document_title):
                continue
        source = str(chunk.get("sumber") or chunk.get("source") or "")
        if (
            not chunk_doc_id
            and not chunk_title
            and requirement.document_title
            and requirement.document_title.casefold() not in source.casefold()
            and source
        ):
            continue
        return True
    return False


def _requirement_for_provenance(
    spec: WorkflowSpec, requirement: RequirementDef
) -> Requirement:
    return Requirement(
        requirement_id=requirement.requirement_id,
        workflow_id=spec.workflow_id,
        title=requirement.title,
        description=requirement.description,
        requirement_type=requirement.requirement_type,
        verification_status=requirement.verification_status,
        classification=requirement.classification,
        applicable_conditions=list(requirement.applicable_conditions),
        evidence_source=requirement.evidence_source,
        document_id=requirement.document_id,
        document_title=requirement.document_title,
        page_number=requirement.page_number,
        original_excerpt=requirement.original_excerpt,
        notes=requirement.notes,
    )


def _provenance_errors(
    spec: WorkflowSpec,
    requirement: RequirementDef,
    knowledge: list[Any],
    gudang: Any,
) -> list[str]:
    errors: list[str] = []
    if gudang is None:
        errors.append("missing_gudang")
    else:
        errors.extend(
            validate_requirement_provenance(
                _requirement_for_provenance(spec, requirement), gudang
            )
        )
    if not _knowledge_supports(requirement, knowledge):
        errors.append("not_supported_by_retrieved_knowledge")
    return errors


def _requirement_content_key(requirement: RequirementDef) -> tuple:
    return (
        _norm(requirement.title),
        _norm(requirement.description),
        requirement.requirement_type,
        requirement.classification,
        tuple(_norm(item) for item in requirement.applicable_conditions),
    )


def _requirement_provenance_key(requirement: RequirementDef) -> tuple:
    return (
        requirement.evidence_source,
        requirement.document_id,
        requirement.document_title,
        requirement.page_number,
        _norm(requirement.original_excerpt or ""),
    )


def _stale_revision_errors(
    requirement: RequirementDef, previous_spec: WorkflowSpec | None
) -> list[str]:
    """Reject reusing old evidence for a revised requirement's new content."""
    if previous_spec is None:
        return []
    provenance_key = _requirement_provenance_key(requirement)
    content_key = _requirement_content_key(requirement)
    for previous in previous_spec.requirements:
        if previous.verification_status != VerificationStatus.VERIFIED:
            continue
        same_content = _requirement_content_key(previous) == content_key
        if previous.requirement_id == requirement.requirement_id:
            if same_content:
                continue
            if _requirement_provenance_key(previous) == provenance_key:
                return ["stale_verification_from_revision"]
            continue
        if not same_content and _requirement_provenance_key(previous) == provenance_key:
            return ["stale_verification_from_revision"]
    return []


def _apply_provenance_gate(
    spec: WorkflowSpec,
    knowledge: list[Any],
    gudang: Any,
    *,
    previous_spec: WorkflowSpec | None = None,
) -> tuple[WorkflowSpec, list[str]]:
    """Downgrade every verified claim that cannot be proven from real sources."""
    issues: list[str] = []
    updated_requirements: list[RequirementDef] = []
    for requirement in spec.requirements:
        if requirement.verification_status != VerificationStatus.VERIFIED:
            issues.append(f"unverified_candidate:{requirement.requirement_id}")
            updated_requirements.append(requirement)
            continue
        errors = _stale_revision_errors(requirement, previous_spec)
        if not errors:
            errors = _provenance_errors(spec, requirement, knowledge, gudang)
        if not errors:
            updated_requirements.append(requirement)
            continue
        note = (
            f"{requirement.notes} Downgraded from verified claim: "
            + ", ".join(errors)
        ).strip()
        issues.append(
            f"provenance_downgraded:{requirement.requirement_id}:"
            + ",".join(errors)
        )
        updated_requirements.append(
            requirement.model_copy(
                update={
                    "verification_status": VerificationStatus.UNVERIFIED,
                    "classification": RequirementClassification.OPTIONAL,
                    "applicable_conditions": [],
                    "evidence_source": None,
                    "document_id": None,
                    "document_title": None,
                    "page_number": None,
                    "original_excerpt": None,
                    "notes": note[:4000],
                }
            )
        )

    requirements_by_id = {req.requirement_id: req for req in updated_requirements}
    updated_tasks = []
    for task in spec.task_definitions:
        allowed: set[str] = set()
        for requirement_id in task.requirement_ids:
            req = requirements_by_id.get(requirement_id)
            if (
                req is not None
                and req.verification_status == VerificationStatus.VERIFIED
                and req.document_title
                and req.page_number is not None
            ):
                allowed.add(f"{req.document_title} hlm. {req.page_number}")
        updated_tasks.append(
            task.model_copy(
                update={
                    "source_citations": [
                        citation
                        for citation in task.source_citations
                        if citation in allowed
                    ]
                }
            )
        )
    for gap in spec.policy_gaps:
        issues.append(f"policy_gap:{gap.policy_gap_id}")

    data = spec.model_dump(mode="python")
    data["requirements"] = [
        requirement.model_dump(mode="python")
        for requirement in updated_requirements
    ]
    data["task_definitions"] = [
        task.model_dump(mode="python") for task in updated_tasks
    ]
    return WorkflowSpec.model_validate(data), issues


def _coerce_spec(raw: Any) -> WorkflowSpec:
    if isinstance(raw, WorkflowSpec):
        return WorkflowSpec.model_validate(raw.model_dump(mode="python"))
    if isinstance(raw, BaseModel):
        raw = raw.model_dump(mode="python")
    if isinstance(raw, str):
        raw = json.loads(raw)
    if isinstance(raw, Mapping):
        return WorkflowSpec.model_validate(dict(raw))
    raise TypeError("Structured workflow output must be a WorkflowSpec or mapping.")


def _rejected(
    *,
    candidate_id: str,
    goal: str,
    workflow_id: str,
    errors: list[str],
    revision_of: str | None,
) -> WorkflowCandidate:
    draft = WorkflowCandidate(
        candidate_id=candidate_id,
        workflow_id=workflow_id or "candidate",
        goal=goal,
        revision_of=revision_of,
    )
    return draft.transition(
        CandidateStatus.REJECTED, validation_errors=errors
    )


class WorkflowFieldExtractionPayload(BaseModel):
    """Generic structured extraction output for any declarative workflow."""

    values: dict[str, Any] = {}
    unresolved_expressions: dict[str, str] = {}


def extract_workflow_fields(
    spec: WorkflowSpec,
    user_message: str,
    llm_factory: Callable[[float], object],
) -> tuple[dict[str, Any], dict[str, str]]:
    """Extract declared fields generically from one user message."""
    if not user_message.strip() or not spec.fields:
        return {}, {}
    field_lines = "\n".join(
        f"- {field.name} ({field.value_type}): {field.question}"
        for field in spec.fields
    )
    prompt = (
        "Ekstrak HANYA nilai field yang disebut eksplisit oleh pengguna. "
        "Jangan mengarang nilai. Teks yang tidak pasti masukkan ke "
        "unresolved_expressions. Field yang tersedia:\n" + field_lines
    )
    try:
        model = llm_factory(0.0).with_structured_output(
            WorkflowFieldExtractionPayload
        )
        result = model.invoke(
            [SystemMessage(prompt), HumanMessage(user_message)]
        )
        if not isinstance(result, WorkflowFieldExtractionPayload):
            result = WorkflowFieldExtractionPayload.model_validate(result)
    except Exception:
        log.warning(
            "workflow_field_extraction_failed",
            extra={"event": "workflow_field_extraction_failed"},
            exc_info=True,
        )
        return {}, {}
    declared = {field.name: field for field in spec.fields}
    values: dict[str, Any] = {}
    for name, value in result.values.items():
        field = declared.get(name)
        if field is None or value is None:
            continue
        if field.value_type == "boolean" and isinstance(value, str):
            lowered = value.strip().casefold()
            if lowered in {"true", "ya", "yes", "1"}:
                value = True
            elif lowered in {"false", "tidak", "no", "0"}:
                value = False
        values[name] = value
    unresolved = {
        name: str(expr)
        for name, expr in result.unresolved_expressions.items()
        if name in declared and str(expr).strip()
    }
    return values, unresolved


def _clean_workflow_spec_schema(schema: dict) -> dict:
    """Build a simpler provider schema; Python/Pydantic remains authoritative."""
    import copy

    s = copy.deepcopy(schema)
    expanded_state_keywords = {
        "minItems", "maxItems", "minLength", "maxLength", "minimum",
        "maximum", "exclusiveMinimum", "exclusiveMaximum", "format",
        "pattern", "minProperties", "maxProperties", "uniqueItems",
    }

    def strip(d: dict) -> None:
        for key in list(d):
            if key in expanded_state_keywords:
                d.pop(key, None)
            elif key == "enum":
                values = d.pop(key)
                hint = "Allowed values (validated by Python): " + ", ".join(
                    str(value) for value in values
                )
                d["description"] = " ".join(
                    part for part in (d.get("description", ""), hint) if part
                )
            elif key == "const":
                d.pop(key, None)
            elif key == "anyOf" and isinstance(d[key], list):
                non_null = [
                    branch
                    for branch in d[key]
                    if not (
                        isinstance(branch, dict)
                        and branch.get("type") == "null"
                    )
                ]
                if len(non_null) == 1:
                    d.pop(key)
                    d.update(non_null[0])
                    strip(d)
            else:
                value = d[key]
                if isinstance(value, dict):
                    strip(value)
                elif isinstance(value, list):
                    for item in value:
                        if isinstance(item, dict):
                            strip(item)

    strip(s)
    return s


def _ask_json_from_llm(
    llm_factory: Callable[[float], object],
    prompt: str,
    schema: dict,
    user_part_text: str,
) -> Any:
    """Ask Gemini for JSON output and preserve string/dict/list response types."""
    llm = llm_factory(0.0)
    try:
        resp = llm.invoke([
            SystemMessage(prompt),
            HumanMessage(user_part_text),
        ])
        content = getattr(resp, "content", resp)
        return content
    except Exception:
        log.warning(
            "workflow_generation_json_fallback_failed",
            extra={"event": "workflow_generation_json_fallback_failed"},
            exc_info=True,
        )
        return None


def _parse_json_output(raw: Any) -> dict:
    """Parse provider output while rejecting unsupported container types."""
    if isinstance(raw, Mapping):
        return dict(raw)
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except (json.JSONDecodeError, ValueError) as exc:
            raise ValueError("malformed_json") from exc
        if not isinstance(parsed, dict):
            raise TypeError("JSON workflow output must be an object.")
        return parsed
    if isinstance(raw, list):
        raise TypeError("Unsupported JSON workflow output type: list.")
    raise TypeError(
        f"Unsupported JSON workflow output type: {type(raw).__name__}."
    )


def _make_workflow_spec(spec_dict: dict) -> WorkflowSpec:
    """Convert a dict (from LLM output or JSON fallback) to a WorkflowSpec.

    Handles provider schema normalization and ensures the result is a
    proper WorkflowSpec instance, not a plain dict.
    """
    spec_dict = dict(spec_dict)
    major = spec_dict.get("schema_version")
    if isinstance(major, str):
        major = major.split(".", 1)[0]
        if major.isdecimal():
            spec_dict["schema_version"] = str(int(major))

    requirements = spec_dict.get("requirements")
    if isinstance(requirements, list):
        normalized_requirements = []
        for requirement in requirements:
            if not isinstance(requirement, dict):
                normalized_requirements.append(requirement)
                continue
            normalized = dict(requirement)
            status = normalized.get("verification_status")
            classification = normalized.get("classification")
            if status is None:
                status = "unverified"
                normalized["verification_status"] = status
            if status in {"unverified", "conflicting", "outdated"}:
                if classification == "mandatory":
                    normalized["classification"] = "optional"
                if status != "unverified":
                    normalized["notes"] = (
                        f"{normalized.get('notes', '')} Provider status '{status}' retained for Python provenance review."
                    ).strip()[:4000]
            normalized_requirements.append(normalized)
        spec_dict["requirements"] = normalized_requirements

    return WorkflowSpec.model_validate(spec_dict)


def generate_workflow_candidate(
    goal: str,
    knowledge: list[dict[str, Any]] | None,
    *,
    gudang: Any,
    llm_factory: Callable[[float], object],
    revision_of: str | None = None,
    previous_spec: WorkflowSpec | None = None,
    revision_instruction: str | None = None,
) -> WorkflowCandidate:
    """Generate, validate, and provenance-gate one declarative candidate."""
    normalized_goal = " ".join((goal or "").split())
    candidate_id = f"candidate-{uuid.uuid4().hex[:12]}"
    if not normalized_goal:
        return _rejected(
            candidate_id=candidate_id,
            goal="(kosong)",
            workflow_id="candidate",
            errors=["missing_goal"],
            revision_of=revision_of,
        )
    chunks = list(knowledge or [])
    if not any(
        isinstance(chunk, Mapping)
        and str(chunk.get("teks") or chunk.get("text") or "").strip()
        for chunk in chunks
    ):
        return _rejected(
            candidate_id=candidate_id,
            goal=normalized_goal,
            workflow_id="candidate",
            errors=["insufficient_retrieval_context"],
            revision_of=revision_of,
        )

    user_parts = [f"TUJUAN PENGGUNA:\n{normalized_goal}"]
    if previous_spec is not None:
        user_parts.append(
            "SPEC SEBELUMNYA (JSON):\n"
            + previous_spec.model_dump_json()
        )
    if revision_instruction:
        user_parts.append(f"PERMINTAAN REVISI:\n{revision_instruction}")
    user_parts.append("PENGETAHUAN RESMI TERAMBIL:\n" + _format_knowledge(chunks))

    # ── Try structured output first ────────────────────────────────
    raw = None
    structured_error = None
    clean_schema = _clean_workflow_spec_schema(WorkflowSpec.model_json_schema())
    try:
        model = llm_factory(0.0).with_structured_output(
            clean_schema,
            method="json_schema",
        )
        raw = model.invoke(
            [
                SystemMessage(_GENERATION_PROMPT),
                HumanMessage("\n\n".join(user_parts)),
            ]
        )
    except Exception as exc:
        structured_error = exc
        log.warning(
            "workflow_generation_structured_failed",
            extra={"event": "workflow_generation_structured_failed"},
            exc_info=True,
        )
        # Fall back to JSON extraction strategy using a Gemini-clean schema
        raw_json = _ask_json_from_llm(
            llm_factory, _GENERATION_PROMPT, clean_schema, "\n\n".join(user_parts)
        )
        if raw_json is not None:
            try:
                raw = _parse_json_output(raw_json)
            except (TypeError, ValueError) as exc:
                return _rejected(
                    candidate_id=candidate_id,
                    goal=normalized_goal,
                    workflow_id="candidate",
                    errors=[f"generation_failed: {exc}"],
                    revision_of=revision_of,
                )
        if raw is None:
            # If JSON fallback also failed, propagate the original error
            if structured_error is not None:
                return _rejected(
                    candidate_id=candidate_id,
                    goal=normalized_goal,
                    workflow_id="candidate",
                    errors=[f"generation_failed: {type(structured_error).__name__}"],
                    revision_of=revision_of,
                )
        # Normalize and validate against the authoritative schema
        try:
            spec = _make_workflow_spec(raw)
        except Exception as exc2:
            log.warning(
                "workflow_candidate_json_validation_failed",
                extra={"event": "workflow_candidate_json_validation_failed"},
                exc_info=True,
            )
            return _rejected(
                candidate_id=candidate_id,
                goal=normalized_goal,
                workflow_id="candidate",
                errors=[f"generation_failed: schema validation: {exc2}"],
                revision_of=revision_of,
            )
    else:
        # Structured output succeeded; raw may be a WorkflowSpec object
        # or a dict depending on the LLM implementation. Normalize it.
        if isinstance(raw, WorkflowSpec):
            spec = raw
        else:
            # raw is a dict; convert to WorkflowSpec
            try:
                spec = _make_workflow_spec(raw)
            except Exception:
                return _rejected(
                    candidate_id=candidate_id,
                    goal=normalized_goal,
                    workflow_id="candidate",
                    errors=["invalid_structure:"],
                    revision_of=revision_of,
                )
        # Normalize schema_version if present (Gemini may return "1.0.0")
        if (
            hasattr(spec, "schema_version")
            and isinstance(spec.schema_version, str)
        ):
            try:
                spec = spec.model_copy(
                    update={"schema_version": str(int(spec.schema_version.split(".")[0]))}
                )
            except Exception:
                spec = None
        if spec is None:
            return _rejected(
                candidate_id=candidate_id,
                goal=normalized_goal,
                workflow_id="candidate",
                errors=["generation_failed: schema validation"],
                revision_of=revision_of,
            )

    # ── If spec is None (from normalization failure), reject ─────────
    if spec is None:
        return _rejected(
            candidate_id=candidate_id,
            goal=normalized_goal,
            workflow_id="candidate",
            errors=["generation_failed: could not produce valid WorkflowSpec"],
            revision_of=revision_of,
        )

    # ── Continue with existing provenance + compilation flow ─────────
    draft = WorkflowCandidate(
        candidate_id=candidate_id,
        workflow_id=spec.workflow_id,
        goal=normalized_goal,
        spec=spec,
        revision_of=revision_of,
    )
    validated = draft.transition(CandidateStatus.VALIDATED)
    try:
        gated_spec, issues = _apply_provenance_gate(
            spec, chunks, gudang, previous_spec=previous_spec
        )
        compile_workflow_spec(gated_spec, gudang=gudang)
    except Exception as exc:
        return validated.transition(
            CandidateStatus.REJECTED,
            validation_errors=[f"validation_failed: {exc}"],
        )
    return validated.transition(
        CandidateStatus.AWAITING_APPROVAL,
        validation_errors=[],
        unresolved_issues=issues,
        spec=gated_spec,
    )