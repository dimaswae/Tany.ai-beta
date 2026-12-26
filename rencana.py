"""Artefak rencana: dibuat, diperbarui, dan disimpan per ruang kerja."""

import json
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

FOLDER_DATA = Path("data_rencana")
ZONA_WIB = timezone(timedelta(hours=7))


def hari_ini() -> date:
    return datetime.now(ZONA_WIB).date()


def id_baru() -> str:
    return uuid.uuid4().hex


def muat_ruang(id_ruang: str) -> dict:
    berkas = FOLDER_DATA / f"{id_ruang}.json"
    if re.fullmatch(r"[0-9a-f]{32}", id_ruang) and berkas.exists():
        ruang = json.loads(berkas.read_text(encoding="utf-8"))
        # Data lama hanya punya "selesai" (True/False); ubah ke status Kanban.
        for rencana in ruang["rencana"]:
            for tahap in rencana["tahapan"]:
                tahap.setdefault("status", "selesai" if tahap.pop("selesai", False) else "belum")
        return ruang
    return {"riwayat": [], "rencana": []}


def simpan_ruang(id_ruang: str, ruang: dict) -> None:
    FOLDER_DATA.mkdir(exist_ok=True)
    berkas = FOLDER_DATA / f"{id_ruang}.json"
    berkas.write_text(json.dumps(ruang, ensure_ascii=False, indent=2), encoding="utf-8")


def cari_rencana(ruang: dict, id_rencana: str) -> dict | None:
    return next((rencana for rencana in ruang["rencana"] if rencana["id"] == id_rencana), None)


def simpan_rencana(ruang, judul, tanggal_target, tahapan, id_rencana=None) -> str:
    """Membuat rencana baru, atau merevisi rencana lama tanpa menghilangkan status."""
    tanggal_awal = hari_ini()
    jumlah_hari = (date.fromisoformat(tanggal_target) - tanggal_awal).days
    if jumlah_hari <= 0 or not tahapan:
        return "Tanggal target harus setelah hari ini dan tahapan tidak boleh kosong."

    rencana = cari_rencana(ruang, id_rencana)
    if rencana is None:
        rencana = {"id": id_baru()[:6], "tahapan": []}
        ruang["rencana"].append(rencana)
    status_lama = {tahap["nama"]: tahap["status"] for tahap in rencana["tahapan"]}

    rencana["judul"] = judul
    rencana["tanggal_target"] = tanggal_target
    rencana["tahapan"] = [
        {
            "nama": tahap["nama"],
            "rincian": list(tahap.get("rincian", [])),
            "tenggat": (tanggal_awal + timedelta(days=round(jumlah_hari * nomor / len(tahapan)))).isoformat(),
            "status": status_lama.get(tahap["nama"], "belum"),
        }
        for nomor, tahap in enumerate(tahapan, start=1)
    ]
    return f"Rencana tersimpan dengan id {rencana['id']}.\n{ringkas_rencana(rencana)}"


def perbarui_progres(ruang, id_rencana, nomor_tahapan, status) -> str:
    rencana = cari_rencana(ruang, id_rencana)
    if rencana is None:
        return "Rencana tidak ditemukan."
    if status not in ("belum", "proses", "selesai"):
        return "Status harus belum, proses, atau selesai."
    for nomor in nomor_tahapan:
        if 1 <= int(nomor) <= len(rencana["tahapan"]):
            rencana["tahapan"][int(nomor) - 1]["status"] = status
    return ringkas_rencana(rencana)


def ringkas_rencana(rencana: dict) -> str:
    baris = [f"[id {rencana['id']}] {rencana['judul']} (target {rencana['tanggal_target']})"]
    for nomor, tahap in enumerate(rencana["tahapan"], start=1):
        baris.append(f"{nomor}. {tahap['nama']} - {tahap['status']}, tenggat {tahap['tenggat']}")
    return "\n".join(baris)


def ke_markdown(rencana: dict) -> str:
    baris = [f"# {rencana['judul']}", f"Target: {rencana['tanggal_target']}", ""]
    for tahap in rencana["tahapan"]:
        tanda = {"belum": " ", "proses": "~", "selesai": "x"}[tahap["status"]]
        baris.append(f"- [{tanda}] **{tahap['nama']}** (tenggat {tahap['tenggat']})")
        baris += [f"  - {butir}" for butir in tahap["rincian"]]
    return "\n".join(baris)
