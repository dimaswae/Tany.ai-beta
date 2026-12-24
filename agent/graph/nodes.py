"""Graph nodes and conditional routing for the Tany.AI orchestrator."""

from __future__ import annotations

import time
from collections.abc import Callable

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

from agent.config import MAKS_LANGKAH, PROMPT_SISTEM
from agent.graph.state import GraphState
from agent.tools import Sesi, buat_alat
from planner.gathering import gather_information
from planner.intent import (
    is_kp_planner_cancel,
    is_kp_planner_resume,
    looks_like_question,
)
from planner.workflows import DEFAULT_REGISTRY
from tany.citations import reconcile_agent_citations
from tany.fallback import jawab_sederhana_core, riwayat_ke_pesan, teks_pesan
from tany.knowledge import Gudang
from tany.logging_utils import get_logger

log = get_logger(__name__)


def _elapsed_ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 2)


def _format_planner_response(
    result,
    unresolved: dict,
    *,
    display_name: str = "workflow",
    intro: list[str] | None = None,
) -> str:
    lines: list[str] = []
    if result.is_complete:
        lines.append(f"Informasi awal untuk {display_name} sudah lengkap dan tercatat:")
        for k, v in result.collected.items():
            lines.append(f"- **{k}**: {v}")
        lines.append("\nStatus pengumpulan data: **ready_for_analysis**.")
        return "\n".join(lines)
    if intro:
        lines.extend(intro)
    elif result.collected:
        lines.append("Informasi awal sudah tercatat.")
    else:
        lines.append(
            f"Baik, saya akan membantu mengumpulkan informasi awal untuk {display_name}."
        )
    if unresolved:
        for field, expr in unresolved.items():
            lines.append(
                f"- Nilai `{field}` (\"{expr}\") belum cukup spesifik, mohon sebutkan nilai pastinya jika sudah ada."
            )
    if result.questions:
        lines.append(
            "Saya masih perlu beberapa informasi untuk melanjutkan pengumpulan data:"
        )
        for q in result.questions:
            lines.append(f"- {q}")
    return "\n".join(lines)


def make_nodes(
    *,
    llm_factory: Callable[[float], object],
    retrieve_fn: Callable[[str], list[dict]],
    gudang: Gudang,
    sesi: Sesi,
    prompt_sistem: str = PROMPT_SISTEM,
    maks_langkah: int = MAKS_LANGKAH,
):
    """Build node functions bound to a single turn's ``Sesi`` and dependencies."""
    alat = buat_alat(sesi, retrieve_fn, gudang)
    peta = {a.name: a for a in alat}
    bound_model = None

    def initialize(state: GraphState) -> dict:
        t0 = time.perf_counter()
        messages = (
            [SystemMessage(prompt_sistem)]
            + riwayat_ke_pesan(state.get("conversation_history"))
            + [HumanMessage(state["user_input"])]
        )
        prior_planner = state.get("planner_state") or None
        prior_active = bool(prior_planner and prior_planner.get("active"))
        text = state["user_input"]
        resolved_id, resolve_status = DEFAULT_REGISTRY.resolve_workflow(text)
        if is_kp_planner_cancel(text):
            intent = "planner_cancel"
        elif is_kp_planner_resume(text):
            intent = "planner_resume"
        elif resolve_status == "available" and resolved_id:
            intent = "planner_activation"
            prior_planner = {**(prior_planner or {}), "requested_workflow_id": resolved_id}
        elif resolve_status == "unavailable":
            intent = "planner_unavailable"
            prior_planner = {**(prior_planner or {}), "requested_workflow_id": resolved_id}
        elif resolve_status == "ambiguous":
            intent = "planner_ambiguous"
        elif prior_active and looks_like_question(text):
            intent = "rag"
        elif prior_active:
            intent = "planner_answer"
        else:
            intent = "rag"
        log.info(
            "graph_initialize",
            extra={"event": "graph_initialize", "duration_ms": _elapsed_ms(t0)},
        )
        return {
            "messages": messages,
            "retrieved_knowledge": [],
            "tool_results": [],
            "citations": [],
            "citation_provenance": [],
            "execution_mode": "agent",
            "error": None,
            "iterations": 0,
            "start_time": t0,
            "planner_state": prior_planner,
            "planner_active": intent != "rag",
            "intent": intent,
        }

    def route_after_initialize(state: GraphState) -> str:
        if state.get("intent") != "rag":
            return "planner_gathering"
        return "agent"

    def planner_gathering(state: GraphState) -> dict:
        t0 = time.perf_counter()
        user_input = state["user_input"]
        intent = state.get("intent", "planner_answer")
        prior = dict(state.get("planner_state") or {})
        prior_active = bool(prior.get("active"))
        existing_collected = dict(prior.get("collected") or {})
        existing_unresolved = dict(prior.get("unresolved_expressions") or {})

        def finish(response: str, new_state: dict | None) -> dict:
            start = state.get("start_time", t0)
            log.info(
                "graph_planner_gathering",
                extra={
                    "event": "graph_planner_gathering",
                    "execution_mode": "planner_gathering",
                    "planner_intent": intent,
                    "planner_status": (new_state or {}).get("status"),
                    "duration_ms": _elapsed_ms(t0),
                    "total_ms": _elapsed_ms(start),
                },
            )
            return {
                "final_response": response,
                "citations": [],
                "citation_provenance": [],
                "tool_results": [],
                "execution_mode": "planner_gathering",
                "planner_state": new_state,
            }

        if intent == "planner_unavailable":
            topic = prior.get("requested_workflow_id") or "tersebut"
            available_names = ", ".join(
                wf.display_name for wf in DEFAULT_REGISTRY.list_all() if wf.available
            )
            return finish(
                f"Maaf, workflow perencanaan untuk '{topic}' belum tersedia saat ini. "
                f"Workflow yang sudah tersedia: {available_names}. "
                "Anda tetap dapat mengajukan pertanyaan seputar dokumen akademik.",
                state.get("planner_state"),
            )

        if intent == "planner_ambiguous":
            available_names = ", ".join(
                wf.display_name for wf in DEFAULT_REGISTRY.list_all() if wf.available
            )
            return finish(
                "Saya dapat membantu menyusun rencana akademik, tetapi permintaan Anda masih umum. "
                f"Workflow yang saat ini tersedia: {available_names}. "
                "Bisa sebutkan workflow atau prosedur spesifik yang ingin dipersiapkan?",
                state.get("planner_state"),
            )

        workflow_id = (
            prior.get("requested_workflow_id")
            if intent == "planner_activation" and prior.get("requested_workflow_id")
            else prior.get("workflow_id") or "kp"
        )
        wf = DEFAULT_REGISTRY.get(workflow_id)
        if wf is None or not wf.available:
            return finish(
                f"Workflow '{workflow_id}' tidak ditemukan atau belum tersedia.",
                state.get("planner_state"),
            )

        if intent == "planner_cancel":
            if prior_active:
                new_state = {
                    **prior,
                    "workflow_id": workflow_id,
                    "active": False,
                    "status": "cancelled",
                    "last_user_statement": user_input,
                }
                return finish(
                    f"Sesi {wf.display_name} telah dibatalkan. Informasi yang sudah terkumpul tetap disimpan dan riwayat percakapan lain tidak dihapus.",
                    new_state,
                )
            return finish(
                f"Tidak ada sesi {wf.display_name} yang sedang aktif untuk dibatalkan.",
                prior or None,
            )

        if intent == "planner_activation" and prior_active:
            preserved = {k: v for k, v in prior.items() if k != "requested_workflow_id"}
            return finish(
                f'Sesi {wf.display_name} sebelumnya masih aktif, jadi saya tidak menimpanya. Informasi yang sudah terkumpul tetap aman. Untuk memulai sesi baru, kirim "Batalkan persiapan KP" terlebih dahulu, lalu ulangi permintaan.',
                preserved,
            )

        if intent == "planner_resume":
            if not prior or not prior.get("collected") and not prior.get("status"):
                return finish(
                    f"Belum ada sesi {wf.display_name} yang tersimpan untuk dilanjutkan.",
                    None,
                )
            result = gather_information(
                wf.display_name,
                wf.field_specs,
                new_answers={},
                existing_context=existing_collected,
            )
            response = _format_planner_response(
                result,
                existing_unresolved,
                display_name=wf.display_name,
                intro=[f"Melanjutkan sesi {wf.display_name} yang tersimpan."],
            )
            new_state = {
                "workflow_id": workflow_id,
                "active": not result.is_complete,
                "status": result.status.value,
                "collected": result.collected,
                "missing_required": result.missing_required,
                "unknown_optional": result.unknown_optional,
                "invalid_fields": result.invalid_fields,
                "unresolved_expressions": existing_unresolved,
                "last_user_statement": user_input,
            }
            return finish(response, new_state)

        extracted, new_unresolved = wf.extractor(user_input, llm_factory)
        result = gather_information(
            wf.display_name,
            wf.field_specs,
            new_answers=extracted,
            existing_context=existing_collected,
        )
        merged_unresolved = {**existing_unresolved, **new_unresolved}
        for key in extracted:
            if key not in result.invalid_fields:
                merged_unresolved.pop(key, None)

        response = _format_planner_response(
            result, merged_unresolved, display_name=wf.display_name
        )
        new_state = {
            "workflow_id": workflow_id,
            "active": not result.is_complete,
            "status": result.status.value,
            "collected": result.collected,
            "missing_required": result.missing_required,
            "unknown_optional": result.unknown_optional,
            "invalid_fields": result.invalid_fields,
            "unresolved_expressions": merged_unresolved,
            "last_user_statement": user_input,
        }
        return finish(response, new_state)

    def agent(state: GraphState) -> dict:
        nonlocal bound_model
        t0 = time.perf_counter()
        messages = list(state.get("messages", []))
        iterations = state.get("iterations", 0)
        try:
            if iterations >= maks_langkah:
                final_prompt = messages + [
                    HumanMessage(
                        "Berikan jawaban akhir berdasarkan hasil pencarian di atas."
                    )
                ]
                ai = llm_factory(0.2).invoke(final_prompt)
            else:
                if bound_model is None:
                    bound_model = llm_factory(0.2).bind_tools(alat)
                ai = bound_model.invoke(messages)
            messages.append(ai)
            log.info(
                "graph_llm_invoke",
                extra={
                    "event": "graph_llm_invoke",
                    "iteration": iterations + 1,
                    "duration_ms": _elapsed_ms(t0),
                },
            )
            return {
                "messages": messages,
                "iterations": iterations + 1,
                "error": None,
            }
        except Exception as exc:
            log.exception(
                "agent_failed_using_fallback",
                extra={
                    "event": "agent_failed_using_fallback",
                    "iteration": iterations + 1,
                    "duration_ms": _elapsed_ms(t0),
                },
            )
            return {"error": str(exc), "iterations": iterations + 1}

    def route_after_agent(state: GraphState) -> str:
        if state.get("error"):
            return "fallback"
        messages = state.get("messages", [])
        if not messages:
            return "fallback"
        last = messages[-1]
        if getattr(last, "tool_calls", None) and state.get("iterations", 0) <= maks_langkah:
            return "tools"
        if not teks_pesan(last).strip():
            return "fallback"
        return "finalization"

    def tools(state: GraphState) -> dict:
        t0 = time.perf_counter()
        messages = list(state.get("messages", []))
        last = messages[-1]
        for tc in last.tool_calls:
            try:
                hasil = peta[tc["name"]].invoke(tc["args"])
            except Exception:
                log.exception(
                    "tool_execution_failed",
                    extra={
                        "event": "tool_execution_failed",
                        "tool": str(tc.get("name")),
                    },
                )
                hasil = "Alat gagal dijalankan karena kesalahan internal. Coba lagi atau gunakan alat lain."
            messages.append(
                ToolMessage(
                    content=str(hasil),
                    tool_call_id=tc["id"],
                    name=tc["name"],
                )
            )
        log.info(
            "graph_tools_execute",
            extra={
                "event": "graph_tools_execute",
                "tool_count": len(last.tool_calls),
                "duration_ms": _elapsed_ms(t0),
            },
        )
        return {
            "messages": messages,
            "retrieved_knowledge": list(sesi.terpakai),
            "tool_results": list(sesi.alat),
        }

    def finalization(state: GraphState) -> dict:
        t0 = time.perf_counter()
        last = state["messages"][-1]
        teks, citations, provenance = reconcile_agent_citations(
            teks_pesan(last),
            list(sesi.terpakai),
            riwayat=state.get("conversation_history"),
            gudang=gudang,
        )
        start = state.get("start_time", t0)
        log.info(
            "graph_finalization",
            extra={
                "event": "graph_finalization",
                "execution_mode": "agent",
                "duration_ms": _elapsed_ms(t0),
                "total_ms": _elapsed_ms(start),
            },
        )
        return {
            "final_response": teks,
            "citations": citations,
            "citation_provenance": provenance,
            "tool_results": list(sesi.alat),
            "retrieved_knowledge": list(sesi.terpakai),
            "execution_mode": "agent",
        }

    def fallback(state: GraphState) -> dict:
        t0 = time.perf_counter()
        hasil = jawab_sederhana_core(
            state["user_input"],
            state.get("conversation_history"),
            llm_factory=llm_factory,
            retrieve_fn=retrieve_fn,
            prompt_sistem=prompt_sistem,
        )
        start = state.get("start_time", t0)
        log.info(
            "graph_fallback",
            extra={
                "event": "graph_fallback",
                "execution_mode": "fallback",
                "duration_ms": _elapsed_ms(t0),
                "total_ms": _elapsed_ms(start),
            },
        )
        return {
            "final_response": hasil["jawaban"],
            "citations": hasil["sumber"],
            "tool_results": hasil["alat"],
            "execution_mode": "fallback",
        }

    return {
        "initialize": initialize,
        "route_after_initialize": route_after_initialize,
        "planner_gathering": planner_gathering,
        "agent": agent,
        "route_after_agent": route_after_agent,
        "tools": tools,
        "finalization": finalization,
        "fallback": fallback,
    }
