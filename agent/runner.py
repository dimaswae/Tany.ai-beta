"""Agent execution loop and fallback routing."""

from __future__ import annotations

from collections.abc import Callable

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

from agent.config import MAKS_LANGKAH, PROMPT_SISTEM
from agent.graph.workflow import run_graph
from agent.tools import Sesi, buat_alat
from tany.fallback import jawab_sederhana_core, riwayat_ke_pesan, teks_pesan
from tany.knowledge import Gudang
from tany.logging_utils import get_logger

log = get_logger(__name__)


def jalankan_agen(
    pertanyaan: str,
    riwayat,
    sesi: Sesi,
    *,
    llm_factory: Callable[[float], object],
    retrieve_fn: Callable[[str], list[dict]],
    gudang: Gudang,
    prompt_sistem: str = PROMPT_SISTEM,
    maks_langkah: int = MAKS_LANGKAH,
) -> str:
    """Run the tool-calling loop until the model returns a final answer."""
    alat = buat_alat(sesi, retrieve_fn, gudang)
    peta = {a.name: a for a in alat}
    model = llm_factory(0.2).bind_tools(alat)
    pesan = (
        [SystemMessage(prompt_sistem)]
        + riwayat_ke_pesan(riwayat)
        + [HumanMessage(pertanyaan)]
    )
    for _ in range(maks_langkah):
        ai = model.invoke(pesan)
        pesan.append(ai)
        if not ai.tool_calls:
            return teks_pesan(ai)
        for tc in ai.tool_calls:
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
            pesan.append(
                ToolMessage(
                    content=str(hasil), tool_call_id=tc["id"], name=tc["name"]
                )
            )
    pesan.append(
        HumanMessage("Berikan jawaban akhir berdasarkan hasil pencarian di atas.")
    )
    return teks_pesan(llm_factory(0.2).invoke(pesan))


def jawab_sederhana(
    pertanyaan: str,
    riwayat=None,
    *,
    llm_factory: Callable[[float], object],
    retrieve_fn: Callable[[str], list[dict]],
    prompt_sistem: str = PROMPT_SISTEM,
) -> dict:
    """Delegate to the non-agent fallback RAG pipeline."""
    return jawab_sederhana_core(
        pertanyaan,
        riwayat,
        llm_factory=llm_factory,
        retrieve_fn=retrieve_fn,
        prompt_sistem=prompt_sistem,
    )


def jawab(
    pertanyaan: str,
    riwayat=None,
    *,
    gudang: Gudang,
    llm_factory: Callable[[float], object],
    retrieve_fn: Callable[[str], list[dict]],
    prompt_sistem: str = PROMPT_SISTEM,
    maks_langkah: int = MAKS_LANGKAH,
    planner_state: dict | None = None,
) -> dict:
    """Primary entry point: run the LangGraph orchestrator and fall back on failure."""
    if not gudang.chunks:
        if gudang.config_error:
            log.error(
                "index_unavailable",
                extra={"event": "index_unavailable"},
            )
        return {
            "jawaban": "Indeks pengetahuan (`index/`) belum tersedia.",
            "sumber": [],
            "alat": [],
            "execution_mode": "agent",
            "planner_state": planner_state,
        }
    return run_graph(
        pertanyaan,
        riwayat,
        gudang=gudang,
        llm_factory=llm_factory,
        retrieve_fn=retrieve_fn,
        prompt_sistem=prompt_sistem,
        maks_langkah=maks_langkah,
        planner_state=planner_state,
    )
