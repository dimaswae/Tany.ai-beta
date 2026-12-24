"""Agent session state and LangChain tool definitions."""

from __future__ import annotations

from collections.abc import Callable

from langchain_core.tools import tool

from tany.knowledge import Gudang
from tany.logging_utils import get_logger

log = get_logger(__name__)


class Sesi:
    """Tracks chunks and tool calls made during a single agent turn."""

    def __init__(self):
        self.terpakai: list[dict] = []
        self.alat: list[str] = []


def buat_alat(
    sesi: Sesi,
    retrieve_fn: Callable[[str], list[dict]],
    gudang: Gudang,
):
    """Build the standard three knowledge tools bound to ``sesi``."""

    @tool
    def cari_dokumen(pertanyaan: str) -> str:
        """Mencari potongan dokumen resmi layanan kemahasiswaan yang paling relevan dengan pertanyaan."""
        sesi.alat.append(f'cari_dokumen("{pertanyaan}")')
        log.info("tool_call", extra={"event": "tool_call", "tool": "cari_dokumen"})
        hasil = retrieve_fn(pertanyaan)
        if not hasil:
            return "Tidak ada dokumen yang dimuat."
        baris = []
        for p in hasil:
            sesi.terpakai.append(p)
            baris.append(f"[{len(sesi.terpakai)}] ({p['sumber']})\n{p['teks']}")
        return "\n\n".join(baris)

    @tool
    def daftar_dokumen() -> str:
        """Menampilkan daftar dokumen yang menjadi sumber pengetahuan chatbot."""
        sesi.alat.append("daftar_dokumen()")
        log.info("tool_call", extra={"event": "tool_call", "tool": "daftar_dokumen"})
        if not gudang.dokumen:
            return "Belum ada dokumen yang dimuat."
        return "\n".join(f"- {nama}" for nama in gudang.dokumen)

    @tool
    def baca_halaman(dokumen: str, halaman: int) -> str:
        """Membaca isi satu halaman dokumen secara lengkap. Gunakan ID dokumen (mis. 'D023') atau judul persis; bukan potongan nama."""
        sesi.alat.append(f'baca_halaman("{dokumen}", {halaman})')
        log.info("tool_call", extra={"event": "tool_call", "tool": "baca_halaman"})
        halaman_dibaca = gudang.baca_halaman(dokumen, halaman)
        if halaman_dibaca is None:
            log.warning(
                "page_lookup_failed",
                extra={"event": "page_lookup_failed", "tool": "baca_halaman"},
            )
            return "Halaman tidak ditemukan. Gunakan ID dokumen atau judul persis dari daftar_dokumen, dan periksa nomor halamannya."
        sesi.terpakai.append(halaman_dibaca)
        tampil = {
            "sumber": halaman_dibaca["sumber"],
            "teks": halaman_dibaca["teks"],
        }
        return f"[{len(sesi.terpakai)}] ({tampil['sumber']})\n{tampil['teks']}"

    return [cari_dokumen, daftar_dokumen, baca_halaman]
