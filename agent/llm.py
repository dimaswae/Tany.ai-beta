"""Gemini LLM, embedding client initialization, and cosine retrieval helpers."""

from __future__ import annotations

import time
from functools import lru_cache

import numpy as np
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings

from agent.config import MODEL
from tany.knowledge import Gudang
from tany.logging_utils import get_logger

log = get_logger(__name__)

_pakai_task_type = True


@lru_cache(maxsize=None)
def get_llm(api_key: str, model: str = MODEL, suhu: float = 0.2):
    return ChatGoogleGenerativeAI(model=model, temperature=suhu, google_api_key=api_key)


@lru_cache(maxsize=None)
def get_emb(api_key: str, embed_model: str):
    return GoogleGenerativeAIEmbeddings(model=embed_model, google_api_key=api_key)


def _embed(fungsi):
    global _pakai_task_type
    for percobaan in range(5):
        try:
            return fungsi(_pakai_task_type)
        except Exception as e:
            pesan = str(e)
            if _pakai_task_type and "task" in pesan.lower() and "400" in pesan:
                _pakai_task_type = False
                continue
            if percobaan == 4:
                log.error(
                    "embedding_request_failed",
                    extra={"event": "embedding_request_failed"},
                    exc_info=True,
                )
                raise
            log.warning(
                "embedding_request_retry",
                extra={"event": "embedding_request_retry"},
            )
            time.sleep(20)


def embed_pertanyaan(teks: str, emb_client) -> np.ndarray:
    v = _embed(
        lambda tt: emb_client.embed_query(
            teks, task_type="RETRIEVAL_QUERY" if tt else None
        )
    )
    return np.array(v, dtype="float32")


def retrieve(
    pertanyaan: str,
    gudang: Gudang,
    embed_fn,
    k: int = 5,
) -> list[dict]:
    if gudang.vektor is None:
        return []
    q = embed_fn(pertanyaan)
    q = q / np.linalg.norm(q)
    skor = gudang.vektor @ q
    return [
        {**gudang.chunks[i], "skor": float(skor[i])}
        for i in np.argsort(-skor)[:k]
    ]
