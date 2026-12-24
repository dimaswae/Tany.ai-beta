"""Thin Streamlit entry point for Tany.AI (Sahabat Layanan)."""

from __future__ import annotations

import numpy as np
import streamlit as st
from dotenv import load_dotenv

from agent.config import (
    DEFAULT_EMBED_MODEL,
    MAKS_LANGKAH,
    MODEL,
    PROMPT_SISTEM,
    get_secret,
)
from agent.llm import (
    embed_pertanyaan as _embed_pertanyaan,
    get_emb,
    get_llm,
    retrieve as _retrieve,
)
from agent.runner import (
    jalankan_agen as _jalankan_agen,
    jawab as _jawab,
    jawab_sederhana as _jawab_sederhana,
)
from agent.tools import Sesi, buat_alat as _buat_alat
from tany.knowledge import DEFAULT_INDEX_DIR, DEFAULT_MANIFEST_PATH, Gudang, embed_slug
from tany.logging_utils import configure_logging
from ui.chat import render_app

load_dotenv()
configure_logging()


def _get_secret(name: str, default: str | None = None) -> str | None:
    return get_secret(name, default, secrets=st.secrets)


API_KEY = _get_secret("GEMINI_API_KEY")
if not API_KEY:
    st.error("GEMINI_API_KEY belum diisi. Isi di `.env` (lokal) atau Streamlit Secrets (cloud).")
    st.stop()

EMBED_MODEL = _get_secret("GEMINI_EMBED_MODEL") or DEFAULT_EMBED_MODEL


def llm(suhu: float = 0.2):
    return get_llm(API_KEY, model=MODEL, suhu=suhu)


def emb():
    return get_emb(API_KEY, embed_model=EMBED_MODEL)


def embed_pertanyaan(teks: str) -> np.ndarray:
    return _embed_pertanyaan(teks, emb())


@st.cache_resource
def get_gudang() -> Gudang:
    g = Gudang(DEFAULT_INDEX_DIR, DEFAULT_MANIFEST_PATH)
    g.muat_dari_index(embed_slug(EMBED_MODEL))
    return g


GUDANG = get_gudang()


def retrieve(pertanyaan: str, k: int = 5) -> list[dict]:
    return _retrieve(pertanyaan, GUDANG, embed_pertanyaan, k=k)


def buat_alat(sesi: Sesi):
    return _buat_alat(sesi, retrieve, GUDANG)


def jalankan_agen(pertanyaan: str, riwayat, sesi: Sesi) -> str:
    return _jalankan_agen(
        pertanyaan,
        riwayat,
        sesi,
        llm_factory=llm,
        retrieve_fn=retrieve,
        gudang=GUDANG,
        prompt_sistem=PROMPT_SISTEM,
        maks_langkah=MAKS_LANGKAH,
    )


def jawab_sederhana(pertanyaan: str, riwayat=None) -> dict:
    return _jawab_sederhana(
        pertanyaan,
        riwayat,
        llm_factory=llm,
        retrieve_fn=retrieve,
        prompt_sistem=PROMPT_SISTEM,
    )


def jawab(pertanyaan: str, riwayat=None, planner_state: dict | None = None) -> dict:
    return _jawab(
        pertanyaan,
        riwayat,
        gudang=GUDANG,
        llm_factory=llm,
        retrieve_fn=retrieve,
        prompt_sistem=PROMPT_SISTEM,
        maks_langkah=MAKS_LANGKAH,
        planner_state=planner_state,
    )


render_app(jawab)
