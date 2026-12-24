"""Fallback RAG path with logging and safe query-rewrite error handling."""

from __future__ import annotations

import re
from typing import Callable

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import BaseModel

from tany.citations import map_structured_chunks
from tany.logging_utils import get_logger

log = get_logger(__name__)


class Keluaran(BaseModel):
    jawaban: str
    nomor_sumber: list[int]


def teks_pesan(pesan) -> str:
    t = getattr(pesan, "text", None)
    if isinstance(t, str):
        return t
    if callable(t):
        return t()
    return str(pesan.content)


def bersihkan(teks: str) -> str:
    return re.split(r"\n\n(?:\*\*Sumber:\*\*|\*Alat yang dipakai)", teks)[0]


def riwayat_ke_pesan(riwayat, maks: int = 6):
    pesan = []
    for m in (riwayat or [])[-maks * 2:]:
        kelas = HumanMessage if m["role"] == "user" else AIMessage
        pesan.append(kelas(bersihkan(m["content"])))
    return pesan


def buat_pertanyaan_mandiri(
    pertanyaan: str,
    riwayat,
    llm_factory: Callable,
) -> str:
    if not riwayat:
        return pertanyaan
    teks_riwayat = "\n".join(
        ("Mahasiswa: " if m["role"] == "user" else "Asisten: ") + bersihkan(m["content"])
        for m in riwayat[-8:]
    )
    try:
        hasil = teks_pesan(
            llm_factory(0).invoke(
                [
                    HumanMessage(
                        f"Riwayat percakapan:\n{teks_riwayat}\n\nPertanyaan terakhir mahasiswa: {pertanyaan}\n\n"
                        "Tulis ulang pertanyaan terakhir menjadi satu pertanyaan lengkap yang bisa dipahami tanpa riwayat. "
                        "Jika sudah lengkap, tulis apa adanya. Keluarkan hanya pertanyaannya."
                    )
                ]
            )
        ).strip()
        return hasil or pertanyaan
    except Exception:
        log.warning(
            "fallback_query_rewrite_failed",
            extra={"event": "fallback_query_rewrite_failed"},
            exc_info=True,
        )
        return pertanyaan


def jawab_sederhana_core(
    pertanyaan: str,
    riwayat,
    *,
    llm_factory: Callable,
    retrieve_fn: Callable,
    prompt_sistem: str,
) -> dict:
    mandiri = buat_pertanyaan_mandiri(pertanyaan, riwayat, llm_factory)
    potongan = retrieve_fn(mandiri)
    konteks = "\n\n".join(
        f"[{i}] ({p['sumber']})\n{p['teks']}" for i, p in enumerate(potongan, 1)
    )
    pesan = [
        SystemMessage(
            prompt_sistem
            + "\n\nCatatan: konteks sudah diberikan di bawah; tidak perlu memakai alat. "
            "Isi nomor_sumber dengan nomor konteks yang dipakai (kosong jika menolak atau tidak ada informasinya)."
        ),
        HumanMessage(f"KONTEKS:\n{konteks}\n\nPERTANYAAN:\n{mandiri}"),
    ]
    try:
        hasil = llm_factory(0.2).with_structured_output(Keluaran).invoke(pesan)
        jawaban = hasil.jawaban
        dipakai = map_structured_chunks(hasil.nomor_sumber, potongan)
    except Exception:
        log.warning(
            "fallback_structured_output_failed",
            extra={"event": "fallback_structured_output_failed"},
            exc_info=True,
        )
        jawaban, dipakai = teks_pesan(llm_factory(0.2).invoke(pesan)), []
    return {
        "jawaban": jawaban,
        "sumber": list(dict.fromkeys(p["sumber"] for p in dipakai)),
        "alat": [],
    }
