"""Streamlit presentation and chat interaction logic for Tany.AI."""

from __future__ import annotations

from collections.abc import Callable

import streamlit as st

from tany.logging_utils import get_logger
from ui.styles import CUSTOM_CSS

log = get_logger(__name__)

SUGGESTED_QUESTIONS = [
    ("📋", "Prosedur Cuti Kuliah", "Bagaimana prosedur pengajuan cuti kuliah?"),
    ("🎓", "Kerja Praktik", "Apa syarat pendaftaran Kerja Praktek?"),
    ("📚", "Dokumen Akademik", "Dokumen apa saja yang kamu miliki?"),
]


def proses_pertanyaan(prompt: str, jawab_fn: Callable[[str, list], dict]) -> None:
    """Process a user prompt, invoke ``jawab_fn``, and render the response."""
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Menelusuri dokumen resmi..."):
            sumber = []
            try:
                planner_state = st.session_state.get("planner_state")
                hasil = jawab_fn(
                    prompt,
                    st.session_state.messages[:-1],
                    planner_state=planner_state,
                )
                if "planner_state" in hasil:
                    st.session_state.planner_state = hasil["planner_state"]
                sumber = hasil.get("sumber", [])
                teks = hasil["jawaban"]
                if hasil["sumber"]:
                    teks += "\n\n**Sumber:**\n" + "\n".join(
                        f"- {s}" for s in hasil["sumber"]
                    )
                if hasil["alat"]:
                    teks += (
                        "\n\n*Alat yang dipakai: " + "; ".join(hasil["alat"]) + "*"
                    )
            except Exception as e:
                if "429" in str(e) or "quota" in str(e).lower():
                    log.warning(
                        "chat_request_rate_limited",
                        extra={"event": "chat_request_rate_limited"},
                        exc_info=True,
                    )
                    teks = "Layanan sedang sibuk karena batas kuota API tercapai. Coba lagi beberapa menit lagi."
                else:
                    log.exception(
                        "chat_request_failed",
                        extra={"event": "chat_request_failed"},
                    )
                    teks = "Maaf, terjadi gangguan saat memproses pertanyaanmu. Silakan coba lagi."
        st.markdown(teks)
    st.session_state.messages.append(
        {"role": "assistant", "content": teks, "sumber": sumber}
    )


def render_app(jawab_fn: Callable[[str, list], dict]) -> None:
    """Render the full Sahabat Layanan Streamlit interface."""
    st.set_page_config(
        page_title="Sahabat Layanan — Asisten Kemahasiswaan",
        page_icon="🎓",
        layout="centered",
        initial_sidebar_state="collapsed",
    )

    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

    st.markdown(
        """
    <div class="hero">
        <div class="hero-label">STUDENT SERVICE ASSISTANT</div>
        <h1>Sahabat Layanan</h1>
        <p>
            Asisten cerdas layanan kemahasiswaan yang membantu menemukan
            informasi prosedur, persyaratan, dan administrasi akademik
            berdasarkan dokumen resmi.
        </p>
    </div>
    """,
        unsafe_allow_html=True,
    )

    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "planner_state" not in st.session_state:
        st.session_state.planner_state = None

    if not st.session_state.messages:
        st.markdown(
            """
        <div class="section-title">Apa yang ingin kamu ketahui?</div>
        <div class="section-subtitle">
            Pilih salah satu topik berikut untuk memulai percakapan.
        </div>
        """,
            unsafe_allow_html=True,
        )

        cols = st.columns(3)

        for col, (ikon, judul, pertanyaan) in zip(cols, SUGGESTED_QUESTIONS):
            with col:
                if st.button(
                    f"{ikon}\n\n{judul}\n\nMulai bertanya →",
                    use_container_width=True,
                    key=f"suggest_{judul}",
                ):
                    proses_pertanyaan(pertanyaan, jawab_fn)
                    st.rerun()

        st.markdown("<div style='height: 12px'></div>", unsafe_allow_html=True)

    else:
        st.markdown(
            '<div class="section-title">Percakapan</div>',
            unsafe_allow_html=True,
        )

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    if prompt := st.chat_input(
        "Tanyakan prosedur, persyaratan, atau informasi kemahasiswaan..."
    ):
        proses_pertanyaan(prompt, jawab_fn)
        st.rerun()

    st.markdown(
        """
    <div class="footer-note">
        <strong>Sahabat Layanan</strong> · UIN Sunan Gunung Djati Bandung<br>
        Informasi bersumber dari dokumen resmi yang terindeks.<br>
        Untuk keputusan administratif, silakan konfirmasi kepada bagian
        layanan kemahasiswaan.
    </div>
    """,
        unsafe_allow_html=True,
    )
