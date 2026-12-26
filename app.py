"""Tampilan Streamlit Tany.AI. Jalankan: streamlit run app.py"""

import os
from datetime import date

import streamlit as st
from dotenv import load_dotenv
from google import genai

from asisten import jawab, muat_gudang
from gaya import CSS, kalender_bulan, ringkasan_progres, sapaan
from rencana import cari_rencana, hari_ini, id_baru, ke_markdown, muat_ruang, simpan_ruang

load_dotenv()
st.set_page_config(page_title="Tany.AI", page_icon=":material/school:", layout="wide")

CONTOH_PERTANYAAN = {
    "Apa syarat mengajukan kerja praktik?": ":material/work:",
    "Buatkan rencana sidang proposal dalam 2 bulan": ":material/event_note:",
    "Bagaimana alur pengajuan tugas akhir?": ":material/menu_book:",
}
NAMA_ALAT = {
    "cari_dokumen": "Mencari di dokumen kampus",
    "simpan_rencana": "Menyimpan rencana",
    "perbarui_progres": "Memperbarui progres",
}
KOLOM_KANBAN = {"belum": "Belum mulai", "proses": "Dikerjakan", "selesai": "Selesai"}


def ambil_api_key():
    try:
        return st.secrets["GEMINI_API_KEY"]
    except (KeyError, FileNotFoundError):
        return os.getenv("GEMINI_API_KEY")


@st.cache_resource
def siapkan_client(api_key):
    return genai.Client(api_key=api_key)


@st.cache_resource
def siapkan_gudang():
    return muat_gudang()


def tampilkan_detail(pesan):
    if st.session_state.get("lihat_langkah") and pesan.get("jejak_alat"):
        with st.expander("Langkah agent", expanded=True):
            for nomor, jejak in enumerate(pesan["jejak_alat"], start=1):
                nama = jejak.split("(", 1)[0]
                st.markdown(f"{nomor}. {NAMA_ALAT.get(nama, nama)} (`{nama}`)")
    if pesan.get("sumber"):
        with st.expander("Sumber"):
            for nomor, sumber in enumerate(pesan["sumber"], start=1):
                st.write(f"[{nomor}] {sumber}")


def pilih_tampilan(tampilan):
    st.session_state.tampilan = tampilan


def ubah_status(id_ruang, ruang, tahap, status):
    tahap["status"] = status
    simpan_ruang(id_ruang, ruang)


def hitung_progres(rencana):
    jumlah_selesai = sum(tahap["status"] == "selesai" for tahap in rencana["tahapan"])
    return jumlah_selesai, len(rencana["tahapan"])


def tampilkan_sidebar(ruang):
    with st.sidebar:
        st.header("Tany.AI")
        st.caption("Penasihat dan perencana akademik mahasiswa UIN Bandung")
        st.button(
            "Tanya jawab",
            icon=":material/chat:",
            use_container_width=True,
            type="primary" if st.session_state.tampilan == "chat" else "secondary",
            on_click=pilih_tampilan,
            args=("chat",),
        )
        st.subheader("Rencanaku")
        if not ruang["rencana"]:
            st.caption("Belum ada. Minta dibuatkan lewat chat, ya.")
        for rencana in ruang["rencana"]:
            st.button(
                rencana["judul"],
                key=f"menu_{rencana['id']}",
                icon=":material/view_kanban:",
                use_container_width=True,
                type="primary" if st.session_state.tampilan == rencana["id"] else "secondary",
                on_click=pilih_tampilan,
                args=(rencana["id"],),
            )
        st.divider()
        st.toggle("Tampilkan langkah agent", key="lihat_langkah")
        st.caption("Bookmark alamat halaman ini untuk membuka lagi chat dan rencanamu.")


def tampilkan_panel_kanan(ruang):
    daftar_tenggat = {
        tahap["tenggat"]
        for rencana in ruang["rencana"]
        for tahap in rencana["tahapan"]
        if tahap["status"] != "selesai"
    }
    st.markdown(kalender_bulan(hari_ini(), daftar_tenggat), unsafe_allow_html=True)
    for rencana in ruang["rencana"]:
        jumlah_selesai, jumlah_tahapan = hitung_progres(rencana)
        st.markdown(
            ringkasan_progres(
                rencana["judul"],
                f"{jumlah_selesai}/{jumlah_tahapan} tahapan",
                round(100 * jumlah_selesai / jumlah_tahapan),
            ),
            unsafe_allow_html=True,
        )


def tampilkan_kartu(id_ruang, ruang, rencana, nomor, tahap):
    status = tahap["status"]
    urutan_status = list(KOLOM_KANBAN)
    posisi = urutan_status.index(status)
    with st.container(border=True, key=f"kartu_{status}_{rencana['id']}_{nomor}"):
        st.markdown(f"**{nomor}. {tahap['nama']}**")
        sisa_hari = (date.fromisoformat(tahap["tenggat"]) - hari_ini()).days
        terlambat = " · terlambat" if sisa_hari < 0 and status != "selesai" else ""
        st.caption(f"Tenggat saran: {tahap['tenggat']}{terlambat}")
        with st.expander("Rincian"):
            for butir in tahap["rincian"]:
                st.markdown(f"- {butir}")
        tombol_mundur, tombol_maju = st.columns(2)
        if posisi > 0:
            tombol_mundur.button(
                "Mundur",
                key=f"mundur_{rencana['id']}_{nomor}",
                icon=":material/arrow_back:",
                use_container_width=True,
                on_click=ubah_status,
                args=(id_ruang, ruang, tahap, urutan_status[posisi - 1]),
            )
        if posisi < len(urutan_status) - 1:
            tombol_maju.button(
                "Lanjut",
                key=f"maju_{rencana['id']}_{nomor}",
                icon=":material/arrow_forward:",
                use_container_width=True,
                on_click=ubah_status,
                args=(id_ruang, ruang, tahap, urutan_status[posisi + 1]),
            )


def tampilkan_rencana(id_ruang, ruang, rencana):
    jumlah_selesai, jumlah_tahapan = hitung_progres(rencana)
    sisa_hari = (date.fromisoformat(rencana["tanggal_target"]) - hari_ini()).days
    st.markdown(sapaan(rencana["judul"], f"Target {rencana['tanggal_target']}"), unsafe_allow_html=True)
    st.markdown(
        ringkasan_progres(
            f"{jumlah_selesai} dari {jumlah_tahapan} tahapan selesai",
            f"{max(sisa_hari, 0)} hari lagi menuju target",
            round(100 * jumlah_selesai / jumlah_tahapan),
        ),
        unsafe_allow_html=True,
    )
    # st.columns otomatis menumpuk ke bawah di layar ponsel.
    for kolom, (status, nama_kolom) in zip(st.columns(len(KOLOM_KANBAN)), KOLOM_KANBAN.items()):
        with kolom, st.container(key=f"kolom_{status}"):
            isi_kolom = [
                (nomor, tahap)
                for nomor, tahap in enumerate(rencana["tahapan"], start=1)
                if tahap["status"] == status
            ]
            st.markdown(f"**{nama_kolom}** ({len(isi_kolom)})")
            for nomor, tahap in isi_kolom:
                tampilkan_kartu(id_ruang, ruang, rencana, nomor, tahap)
    st.download_button(
        "Unduh rencana", ke_markdown(rencana), file_name="rencana.md", icon=":material/download:"
    )


api_key = ambil_api_key()
if not api_key:
    st.error("GEMINI_API_KEY belum diisi di .env atau Streamlit Secrets.")
    st.stop()

if "ruang" not in st.query_params:
    st.query_params["ruang"] = id_baru()
id_ruang = st.query_params["ruang"]
ruang = muat_ruang(id_ruang)

gudang = siapkan_gudang()
if "tampilan" not in st.session_state:
    st.session_state.tampilan = "chat"

st.markdown(CSS, unsafe_allow_html=True)
tampilkan_sidebar(ruang)
rencana_terpilih = cari_rencana(ruang, st.session_state.tampilan)
pertanyaan = st.chat_input("Tanya, minta rencana, atau laporkan progresmu")

if rencana_terpilih and not pertanyaan:
    tampilkan_rencana(id_ruang, ruang, rencana_terpilih)
else:
    area_chat, area_kanan = st.columns([2.3, 1], gap="large")
    with area_kanan:
        tampilkan_panel_kanan(ruang)
    with area_chat:
        st.markdown(sapaan("Halo!", "Mau tanya apa atau menyusun rencana apa hari ini?"), unsafe_allow_html=True)
        for pesan in ruang["riwayat"]:
            with st.chat_message(pesan["role"]):
                st.markdown(pesan["content"])
                tampilkan_detail(pesan)
        if not ruang["riwayat"] and not pertanyaan:
            for contoh, ikon in CONTOH_PERTANYAAN.items():
                if st.button(contoh, icon=ikon, use_container_width=True):
                    pertanyaan = contoh

        if pertanyaan:
            st.session_state.tampilan = "chat"
            with st.chat_message("user"):
                st.markdown(pertanyaan)
            try:
                with st.spinner("Membaca dokumen dan menyusun jawaban..."):
                    isi_jawaban, jejak_alat, sumber = jawab(
                        siapkan_client(api_key), gudang, pertanyaan, ruang
                    )
            except Exception as kesalahan:
                st.error(f"Gagal memanggil Gemini: {kesalahan}")
                st.stop()
            ruang["riwayat"] += [
                {"role": "user", "content": pertanyaan},
                {"role": "assistant", "content": isi_jawaban, "jejak_alat": jejak_alat, "sumber": sumber},
            ]
            simpan_ruang(id_ruang, ruang)
            st.rerun()
        st.caption("Jawaban bukan keputusan resmi. Konfirmasi urusan penting ke layanan akademik.")
