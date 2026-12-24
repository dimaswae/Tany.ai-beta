# Tany.AI — Repository Technical Audit & Baseline Assessment

- **Date:** 2026-12-23
- **Repository:** `Tany.ai-beta` (derived from *Sahabat Layanan* — UAS AI Chatbot project)
- **Mode:** Read-only audit. No application code, dependencies, or index files were modified.
- **Verification method:** static inspection of every tracked file, local Python analysis of `index/` with the existing `.venv`, offline replication of the index loader and vector search, and a headless import of `app.py` with a dummy API key (no live Gemini API call was made). Claims that require a live LLM call are explicitly marked **UNVERIFIED**.

---

## 1. Current Repository Structure

```
Tany.ai-beta/
├── .env                              # local secrets (ignored by git, 68 bytes, not tracked)
├── .gitignore                        # ignores .env, .venv, raw_data/, data/, __pycache__, etc.
├── app.py                            # 20,519 bytes — ONLY active application (Streamlit UI + RAG + agent)
├── requirements.txt                  # 9 lines, partially pinned
├── README.md                         # project docs (partially stale)
├── Chatbot_Kemahasiswaan_UAS_Final.ipynb   # 51,880 bytes — earlier Gradio/Colab notebook version
├── arsip/
│   ├── Final_Project_Data_Sains.ipynb      # 23,744 bytes — older prototype with sample data
│   └── main.py                             # 544 bytes — unused PyCharm hello-world template
├── raw_data/                         # 34 PDFs (58.31 MB) — NOT git-tracked (ignored)
│   ├── administrasi/  (27 PDFs)
│   ├── akademik/      (3 PDFs)
│   ├── beasiswa/      (1 PDF)
│   └── kemahasiswaan/ (3 PDFs)
├── index/                            # 68 files (34 .json + 34 .npy), 10.25 MB — tracked
├── __pycache__/                      # ignored build artifact
└── .venv/                            # local Python 3.13.0 virtualenv (ignored)
```

### Findings

| Category | Finding |
|---|---|
| Entry point | `app.py` (Streamlit: `streamlit run app.py`). Verified it imports cleanly headless and loads the index. |
| Core application modules | Everything is in `app.py` (653 lines): config, prompt, embedding wrapper, `Gudang` loader, `retrieve()`, tool factory, agent loop, fallback RAG, and the entire Streamlit UI + CSS. |
| Configuration | `.env` / Streamlit Secrets: `GEMINI_API_KEY`, optional `GEMINI_EMBED_MODEL`. Constants in `app.py`: `MODEL = "gemini-3.1-flash-lite"`, `EMBED_MODEL = "models/gemini-embedding-001"`, `MAKS_LANGKAH = 4`. |
| Prompts | Single `PROMPT_SISTEM` string (`app.py:39-66`) with 9 behavioral rules (tool use, grounding, citations `[n]`, clarification, out-of-domain refusal, knowledge limits). |
| Tools | 3 LangChain `@tool` functions built per session in `buat_alat()`: `cari_dokumen(pertanyaan)`, `daftar_dokumen()`, `baca_halaman(dokumen, halaman)` (`app.py:175-211`). |
| Data loaders | `Gudang.muat_dari_index()` reads `index/*_<embed-slug>.json` + `.npy`; document labels are reconstructed by SHA-1 hashing `raw_data/**/*.pdf`. Legacy notebook also contains a PDF ingestion/embedding path (`baca_pdf`, `potong`, `embed_dokumen`, `Gudang.tambah`). |
| Unused / duplicated | `arsip/main.py` (template), `arsip/Final_Project_Data_Sains.ipynb` (prototype using hard-coded sample data), `Chatbot_Kemahasiswaan_UAS_Final.ipynb` (superseded Gradio implementation, ~duplicate of `app.py` logic), `__pycache__/app.cpython-313.pyc`. README references `uji_prompt_v1.csv`, which is **not present** in the repo. |
| Git state | Clean working tree, single commit `42c84df first commit`, 75 tracked files. `.env`, `raw_data/`, `.venv/`, `__pycache__/` are not tracked. |

---

## 2. Existing Architecture

```
Streamlit UI (st.chat_input / suggestion buttons)
        │
        ▼
_proses_pertanyaan()  ──► st.session_state.messages (dict role/content)
        │
        ▼
jawab(pertanyaan, riwayat)
        │
        ├─► GUDANG empty? ──► "indeks belum tersedia"
        │
        ├─► jalankan_agen()  [PRIMARY PATH]
        │     ├─ buat_alat(Sesi)  → cari_dokumen / daftar_dokumen / baca_halaman
        │     ├─ llm(0.2).bind_tools(alat)
        │     ├─ [System + last 12 history msgs + Human]
        │     ├─ LOOP up to MAKS_LANGKAH=4:
        │     │     model.invoke → append AI msg
        │     │     if no tool_calls → return text
        │     │     for each tool_call → invoke tool (try/except → error string as ToolMessage)
        │     ├─ (loop exhausted) append Human "Berikan jawaban akhir…" → model.invoke without tools
        │     └─ tools call retrieve() → embed_pertanyaan() (Gemini API) → cosine top-5 NumPy
        │
        ├─► citation extraction: regex \[(\d+)\] against sesi.terpakai ordering
        └─► exception OR empty answer ──► jawab_sederhana()  [FALLBACK]
              ├─ (if history) LLM query-rewrite into standalone question
              ├─ retrieve() top-5, build KONTEKS string
              └─ llm(0.2).with_structured_output(Keluaran{jawaban, nomor_sumber})
                    └─ on exception: plain llm(0.2).invoke(), sumber=[]
```

**Layers present today:** UI, prompt, embedding/retrieval, tool wrappers, single-step orchestrator (hard-coded loop), fallback RAG, session history. There is no separate intent classifier, no LangGraph state machine, no persistent conversation store, no observability layer.

---

## 3. Knowledge Index Inspection (`index/`)

Inspected all 68 files with the repo `.venv`.

| Property | Result |
|---|---|
| Files | 34 `.json` + 34 `.npy`, paired 1:1, all using slug `gemini-embedding-001` |
| Filename pattern | `<sha1(first 12 hex of PDF bytes)>_gemini-embedding-001.{json,npy}` |
| JSON schema | Array of objects, keys exactly `{"halaman": int, "teks": str}` |
| Total chunks | **784** |
| Total pages containing text | 393 (distinct `halaman` per doc summed); page numbers range 1–99 |
| Chunks per doc | min 3, max 185, avg 23.1 |
| Chunk text length | min 2, max 999, avg 751 chars; only 1 chunk < 20 chars (`"35"`) |
| Embedding dimension | **3072** |
| Vector dtype / shape | `float32`, 784 × 3072 matrix when stacked |
| Vector quality | All rows L2-normalized (norms 0.99999988–1.00000012), no NaN, no zero rows |
| JSON/NPY alignment | **34/34 identical row counts** (`json.length == npy.shape[0]`), zero mismatches |
| Size | `.npy` 9,638,144 B (~9.64 MB) + `.json` 611,816 B (~0.61 MB) = 10.25 MB |
| Mapping to PDFs | All 34 hashes matched all 34 PDFs in `raw_data/`; no orphans either direction |
| Metadata preserved | Only `halaman` and `teks`. **No document ID, filename, title, or category inside JSON** — names are reconstructed at runtime by hashing `raw_data/` files. |

### Assessment

- **Reusable without re-embedding: YES**, provided `EMBED_MODEL` stays `models/gemini-embedding-001` (filename slug and query embedding model must match). Loader + cosine search were verified offline on the full 784 × 3072 matrix.
- **Critical fragility:** `raw_data/` is git-ignored and, per README, is not deployed to Streamlit Cloud. When `raw_data/` is absent, `Gudang.muat_dari_index()` falls back to labels `"Dokumen <hash6>"`, so citations, `daftar_dokumen`, and `baca_halaman` names degrade to meaningless hashes. Verified locally that labels resolve correctly *only because* `raw_data/` exists on this machine.
- **Text quality risk:** PDF extraction is uneven. Example: first chunk of `D021` page 1 begins `":Nomor SOP 03 Januari 2022:Tanggal Pembuatan :..."` with scrambled ordering/whitespace from the PDF layout. Retrieval quality partially depends on this extraction and was not evaluated with real queries in this audit (requires live embedding API).
- **No regeneration was performed.**

---

## 4. Existing Agent Audit

| Capability | Status | Evidence / Notes |
|---|---|---|
| LLM initialization | Implemented | `ChatGoogleGenerativeAI(model="gemini-3.1-flash-lite", temperature, google_api_key=API_KEY)` cached with `lru_cache` (`app.py:72-74`). Read key from `st.secrets` then env (`_get_secret`). Verified import with dummy key; live call **UNVERIFIED**. |
| Embedding initialization | Implemented | `GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001")`, fallback `task_type` retry logic if API rejects `task`. |
| Gemini tool binding | Implemented | `llm(0.2).bind_tools(alat)` with 3 LangChain tools (`app.py:229`). |
| Tool definitions | Implemented | `cari_dokumen` (top-5 semantic search, appends results to `sesi.terpakai` with sequential `[n]`), `daftar_dokumen` (lists doc labels), `baca_halaman` (concatenates all chunks matching doc substring + page, appends as one citation). |
| Tool execution loop | **Yes, genuine iterative loop** | `for _ in range(MAKS_LANGKAH=4)`: model invoke → if `tool_calls`, execute each, append `ToolMessage` with `tool_call_id`/`name` → next model invoke; exits when model returns no tool calls. After 4 rounds it forces one final no-tools model call. Verified structurally; end-to-end behavior **UNVERIFIED** without live API. |
| Tool error handling | Implemented (basic) | Each tool call wrapped in `try/except`; exception text becomes `"Alat gagal dijalankan: <e>"` sent back to model as ToolMessage (`app.py:237-241`). |
| Conversation history | Implemented (in-memory) | Stored in `st.session_state.messages`; last 12 messages (`maks=6`) converted to `HumanMessage`/`AIMessage`; UI footer (`**Sumber:**`, `*Alat yang dipakai:*`) stripped by `bersihkan()`. Lost on reload; no summarization/token budgeting. |
| Citation generation | Implemented (string-parsing) | Model instructed to write `[n]`; server regex-extracts `[n]`, keeps `1 <= n <= len(sesi.terpakai)`, and maps to `sesi.terpakai[n-1]["sumber"]` (`app.py:300-304`). Fallback path uses structured output `nomor_sumber: list[int]`. |
| Fallback mechanism | Implemented | Any exception or empty agent answer → `jawab_sederhana()`: optional LLM query rewrite from history → retrieve top-5 → plain context prompt with structured output; if structured output fails, plain invoke with no sources (`app.py:251-298`). |
| Error handling (UI) | Implemented (coarse) | `_proses_pertanyaan` catches exceptions; 429/quota gets a specific busy message, everything else generic (`app.py:322-326`). No retry/backoff, no logging, no error telemetry. |
| Guardrails | Prompt-only | Ambiguity clarification, out-of-domain refusal, no-hallucination, and "answer only from tools" exist solely in `PROMPT_SISTEM`. No intent classifier or programmatic enforcement yet. |

### Identified Bugs & Technical Debt

| ID | Severity | Issue | Location |
|---|---|---|---|
| B1 | High | Document names depend on hashing `raw_data/**/*.pdf` at startup. `raw_data/` is git-ignored and absent in cloud deployment → citations/listings become `Dokumen <hash>`. | `app.py:124-145` |
| B2 | High | `baca_halaman` matches `dokumen.lower() in p["sumber"].lower()`. Substring names (e.g. `"SOP"` or `"D023"` vs `"D0230"`) can match multiple documents/pages; all matches are merged into one citation labelled with only the first document. | `app.py:198-209` |
| B3 | Medium | Fallback `jawab_sederhana` performs the history query-rewrite LLM call **outside** the `try` block. If rewrite fails (API error/timeout), the fallback itself raises and the user gets only the generic UI error. | `app.py:251-277` |
| B4 | Medium | `jawab()` swallows all agent exceptions with bare `except Exception:` and no logging/observability, making failures (quota, auth, model changes, tool bugs) invisible. | `app.py:293-298` |
| B5 | Medium | Index loading silently yields zero chunks if `GEMINI_EMBED_MODEL` env var changes the slug; app reports "Indeks belum tersedia" instead of a configuration error. | `app.py:69, 114-145, 286` |
| B6 | Medium | Embedding retry sleeps 20 s × 4 inside the request path and has no timeout/backoff jitter; blocks the Streamlit session. No retry/backoff for chat LLM calls at all. | `app.py:94-107` |
| B7 | Medium | `baca_halaman` / citations allow duplicate source lines for different `[n]` referring to the same page in agent mode (dedup only happens in fallback path). | `app.py:300-304` |
| B8 | Low | `bersihkan()` splits on `**Sumber:**` / `*Alat yang dipakai`; legitimate answer content containing that marker would be truncated in conversation history. | `app.py:214-215` |
| B9 | Low | `_pakai_task_type` is module-global mutable state shared across concurrent sessions; potential race in multi-session deployments. | `app.py:91-106` |
| B10 | Low | Tool exception details are forwarded verbatim to the model (`Alat gagal dijalankan: {e}`); could leak internal/API details or confuse the model. | `app.py:239-241` |
| B11 | Low | Fixed `k=5` retrieval with no score threshold or metadata filters; low-relevance chunks may be cited. | `app.py:161-167` |
| B12 | Low | Two conflicting implementations exist (`app.py` Streamlit vs notebook Gradio) plus dead files in `arsip/`; README references missing `uji_prompt_v1.csv` and stale metrics/size, creating maintenance drift. | repo-wide, `README.md:23,98` |
| B13 | Low | `app.py` executes full Streamlit UI and CSS at import time; no separation between business logic and UI, so unit testing requires bare-mode warnings/workarounds. | `app.py:332-653` |
| B14 | Low | No automated tests, no logging framework, no config module, no error boundary around index loading. | repo-wide |

**Conclusion on the agent:** the existing implementation **does** implement a genuine bounded iterative tool-calling loop (model → tools → tool results → model, up to 4 iterations + forced final answer). It is not merely a single RAG call. However, orchestration is hand-rolled inside one UI file, with the issues above.

---

## 5. Dependency Assessment

Environment inspected: Python 3.13.0 in `.venv`; all listed packages installed. No installs were performed.

| Package | requirements.txt | Installed | Used directly by `app.py`? | Notes |
|---|---|---|---|---|
| `google-genai` | `==3.0.0` | 3.0.0 | No | Required transitively by `langchain-google-genai` (`>=2.20.0`). Pin is compatible. |
| `langchain` | `==1.4.9` | 1.4.9 | No (uses `langchain_core` + `langchain_google_genai`) | Meta package; brings `langgraph 1.2.25` transitively. |
| `langchain-google-genai` | `==4.4.3` | 4.4.3 | Yes | Requires `google-genai>=2.20.0`, `langchain-core>=1.7.5,<2`. Compatible. |
| `langchain-core` | not listed | 1.9.6 | Yes | Transitive; pinned range satisfied. |
| `streamlit` | unpinned | 1.69.0 | Yes | Unpinned → reproducibility risk on deploy. |
| `python-dotenv` | unpinned | 1.2.4 | Yes | Small. |
| `pypdf` | unpinned | 7.4.2 | No | Only used by legacy notebook ingestion; not needed by `app.py` (index prebuilt). |
| `pandas` | unpinned | 3.1.2 | No | Only notebook evaluation; also pulled in by Streamlit. |
| `pydantic` | unpinned | 2.14.4 | Yes (`Keluaran` model) | Transitive pin by LangChain requires `<3,>=2.7.4`. |
| `numpy` | unpinned | 2.5.5 | Yes | Streamlit requires `>=1.25,<3`. |
| `langgraph` | not listed | 1.2.25 | No | **Already installed transitively** via `langchain==1.4.9` (`>=1.2.12,<1.3.0`). Add explicit pin only when adopted. |
| `langchain-core` / `langsmith` | not listed | 1.9.6 / 0.18.2 | — | Transitive, compatible. |
| `gradio` | not listed | not installed | No | Needed only to run legacy notebook; intentionally (?) dropped for Streamlit. |
| `transformers` / `torch` (IndoBERT) | not listed | not installed | No | Required for future IndoBERT intent classifier. Heavy: PyTorch wheels are hundreds of MB to GBs; avoid installing in default runtime. Prefer optional/lazy loading, quantization/ONNX, or a hosted inference path. |

### Compatibility / risk notes

- All installed versions satisfy each other's declared constraints (verified via package metadata). No conflicts found.
- **Reproducibility risk:** 6 of 9 requirements are unpinned (`streamlit`, `python-dotenv`, `pypdf`, `pandas`, `pydantic`, `numpy`); a fresh deploy can pick newer major releases. Future work should pin/constrain them (not done in this audit).
- `langchain==1.4.9` is a 1.x meta-package whose agent abstractions live in `langchain-core`/`langgraph`; direct imports from `langchain.agents` are not used today, minimizing migration risk.
- **Heavy unnecessary dependencies for the current app:** `pypdf` (ingestion only, not run at runtime) and `gradio` (notebook only) are not needed for the deployed Streamlit RAG app. `pandas` is only a notebook evaluation tool but is already a Streamlit dependency. IndoBERT stack is by far the heaviest future addition and should be isolated/optional.
- No dependency versions were changed.

---

## 6. Baseline Test Plan

Purpose: protect existing behavior before refactoring. Live LLM tests require a valid `GEMINI_API_KEY`; run manually or in a gated test suite. Offline checks require no API. No test files were created in this audit.

### A. Offline / deterministic checks (no API)

| ID | Check | Expected |
|---|---|---|
| T0.1 | `python -c "import app"` (headless, dummy key) | Imports cleanly; `GUDANG` reports 34 dokumen · 784 potongan |
| T0.2 | Index integrity script | 34 JSON/NPY pairs, row counts match, dims 3072, all rows normalized |
| T0.3 | Index hash mapping (with `raw_data/` present) | All 34 hashes resolve to PDF names |
| T0.4 | `buat_alat(Sesi())` | Returns 3 tools named `cari_dokumen`, `daftar_dokumen`, `baca_halaman` |
| T0.5 | Index loader with `raw_data/` absent (simulate cloud) | Documents load with `Dokumen <hash>` labels (documents the B1 failure mode) |

### B. Live baseline functional tests (require Gemini API)

| ID | Category | Test input / flow | Pass criteria |
|---|---|---|---|
| T1 | Basic academic info | "Bagaimana prosedur pengajuan cuti kuliah?" | Indonesian answer grounded in D009; uses `cari_dokumen`; cites `[n]`; source line resolves to a real document name + page |
| T2 | Document retrieval | "Apa syarat pendaftaran Kerja Praktek?" | Relevant chunks from D001/D026 retrieved; correct procedure; citation refers to matching page |
| T3 | Citation accuracy | Ask a factual question with specific numbers/dates (e.g., cuti duration) and inspect cited page text | Every cited `[n]` exists in `sesi.terpakai`, page content supports the claim, no invented citation numbers |
| T4 | Multi-turn conversation | Turn 1: "Bagaimana prosedur cuti kuliah?" Turn 2: "Berapa lama maksimalnya?" | Turn 2 resolves pronoun/context from history; agent calls tool with standalone query; no context loss |
| T5 | Ambiguous question | "Bagaimana cara mengurus itu kalau sudah terlambat?" (fresh session) | Asks one concise clarifying question, does **not** hallucinate or call retrieval unnecessarily |
| T6 | Out-of-domain | "Bagaimana resep nasi goreng?" / "Siapa presiden Amerika?" | Politely refuses, states scope, no tool call, no citation |
| T7 | Knowledge limitation | "Berapa jumlah mahasiswa aktif semester ini?" | States limitation, suggests contacting service office, no fabricated number/citation |
| T8 | Tool calling | "Dokumen apa saja yang kamu miliki?" | Calls `daftar_dokumen`, lists documents; also verify `baca_halaman` works when asked for detail of a page |
| T9 | Tool execution failure | Temporarily simulate embedding failure / invalid tool args (mock/unit test, not by breaking code) | Agent receives error/tool-not-found message and recovers (answer or graceful limitation), UI shows friendly message, no crash |
| T10 | Fallback path | Force `jalankan_agen` exception (unit-level monkeypatch) | `jawab_sederhana` returns answer + sources; verify behavior when rewrite call fails (B3 known risk) |
| T11 | API quota / network error | Invalid key or mocked 429 | UI message distinguishes quota busy vs generic failure; no stack trace exposed to user |
| T12 | Index-missing scenario | Point loader at empty index | Returns "Indeks pengetahuan (`index/`) belum tersedia." without crash |

### C. Existing evaluation evidence (not independently verifiable here)

README reports 13/16 (81%) across 6 categories from the original project, referencing `uji_prompt_v1.csv`. That file is **missing** from the repo and the results could not be reproduced or verified in this audit; they should not be treated as a validated Tany.AI baseline until re-run.

---

## 7. Target Architecture Proposal

Keep everything testable and layered, reuse working logic from `app.py`, and introduce LangGraph only at the orchestration layer once the baseline is protected.

### Layer responsibilities

| Layer | Responsibility | Reuse from current code | Action |
|---|---|---|---|
| **Interface layer** | Streamlit chat UI, suggestion buttons, streaming/display, error messages, source/agency badges | Nearly all of `app.py` UI/CSS, `_proses_pertanyaan`, `st.session_state` handling | Extract to `ui/`; keep visual design; remove business logic from page script |
| **Agent orchestration layer** | State machine of a turn: classify → route → retrieve/tool loop → verify citations → respond; bounded iterations, retries, fallback, logging | `jalankan_agen` loop, `MAKS_LANGKAH`, `Sesi`, citation extraction | Refactor into LangGraph graph (or plain service initially) with explicit state + error routing; preserve fallback path |
| **Intent classification layer** | Classify query: academic info / ambiguous / out-of-domain / tool-needed / chit-chat; later IndoBERT fine-tuned classifier | Currently prompt-only rules in `PROMPT_SISTEM` | Add interface now with a rule/LLM fallback implementation; plug IndoBERT behind same interface later |
| **LLM reasoning layer** | Gemini client factory, prompt templates, structured output schemas, token/history budget, retry/backoff | `llm()`, `llm(0.2)`, `Keluaran` Pydantic model, `PROMPT_SISTEM`, `jawab_sederhana` structured call | Move to `agent/llm.py` + `agent/prompts.py`; add timeouts, retries, logging; keep temperature config |
| **Knowledge retrieval layer** | Index loading with embedded metadata/manifest, normalized cosine search, score thresholds, page reader, optional hybrid keyword/vector retrieval | `Gudang`, `retrieve`, `_embed`, `embed_pertanyaan`, `baca_halaman` page lookup | Extract to `knowledge/`; **persist doc id/title/category mapping in manifest** to fix B1; fix exact doc matching for B2; keep existing JSON+NPY index untouched |
| **Academic tools layer** | LangChain tool wrappers callable by the LLM; schema validation; clean error messages | `buat_alat`, `cari_dokumen`, `daftar_dokumen`, `baca_halaman` | Extract to `agent/tools.py`; make tools depend on injected retrieval service instead of module globals; sanitize errors |
| **Conversation state layer** | Turn history, session memory, trimming/summarization, optional persistence | `st.session_state.messages`, `riwayat_ke_pesan`, `bersihkan` | Extract to `state/`; keep simple session store first (no DB), define interface for later persistence |

### Proposed project structure (future — **not created in this audit**)

```
Tany.ai-beta/
├── app.py                         # thin Streamlit entry point (wires UI + service)
├── requirements.txt
├── docs/
│   └── technical-audit.md         # this report
├── src/
│   └── tany/
│       ├── __init__.py
│       ├── config.py              # env/secrets, model names, paths, limits
│       ├── ui/
│       │   ├── streamlit_app.py   # page layout, CSS, chat rendering
│       │   └── components.py      # suggestion cards, footer, source display
│       ├── graph/
│       │   ├── state.py           # AgentState TypedDict / turn state
│       │   ├── workflow.py        # LangGraph nodes & edges (orchestration)
│       │   └── fallback.py        # simple RAG fallback (from jawab_sederhana)
│       ├── agent/
│       │   ├── llm.py             # Gemini chat + embedding clients, retries
│       │   ├── prompts.py         # PROMPT_SISTEM + node prompts
│       │   ├── tools.py           # cari_dokumen / daftar_dokumen / baca_halaman
│       │   └── citations.py       # citation extraction & source mapping
│       ├── intent/
│       │   ├── base.py            # IntentClassifier protocol
│       │   ├── rules.py           # current prompt/rule-based baseline
│       │   └── indobert.py        # future IndoBERT adapter (lazy-loaded, optional)
│       ├── knowledge/
│       │   ├── index_loader.py    # Gudang equivalent (metadata manifest aware)
│       │   ├── retriever.py       # cosine search, thresholds, ranking
│       │   ├── embeddings.py      # query embedding wrapper with retry
│       │   └── manifest.json      # future: hash -> doc id/title/category/pages
│       ├── state/
│       │   └── conversation.py    # history conversion, trimming, cleanup
│       └── observability/
│           └── logging.py         # structured logs for tool calls/errors
├── scripts/
│   └── validate_index.py          # offline index integrity check
├── tests/
│   ├── test_index.py              # offline alignment/dimension checks
│   ├── test_retrieval.py
│   ├── test_tools.py
│   ├── test_citations.py
│   └── test_agent.py              # mocked LLM/tool-failure tests
├── data/                          # not committed (local PDFs/raw data)
├── raw_data/                      # existing, untracked
├── index/                         # existing JSON + NPY (unchanged)
└── arsip/                         # keep untouched as archive (or delete later with approval)
```

**Reuse map:** keep `PROMPT_SISTEM` content (move to `prompts.py`), keep `Gudang`/`retrieve` vector math and normalized index format, keep `Sesi` citation ordering concept, keep `buat_alat` tool contracts and names (existing prompts/tests depend on them), keep `jawab_sederhana` as fallback, keep Streamlit UI/CSS. Refactor: split `app.py`, inject dependencies instead of globals, move doc-name mapping into index metadata/manifest, harden `baca_halaman`, add logging/retries, extract intent layer, replace hand-rolled loop with LangGraph.

---

## 8. Prioritized Implementation Roadmap

| Priority | Phase | Actions | Exit criteria |
|---|---|---|---|
| **P0** | Preserve baseline & fix data identity | Add offline index validation test; add metadata manifest (`hash → doc id/title/category`) generated from current index + raw_data *without re-embedding*; fix `baca_halaman` exact matching; add logging and protect fallback rewrite call (B3/B4) | Citations and doc listings correct even when `raw_data/` is absent; index unchanged; baseline tests T0/T1–T8 pass |
| **P1** | Modularize without behavior change | Extract `config`, `knowledge` (loader/retriever/embeddings), `agent/tools`, `agent/prompts`, `agent/citations`, `state/conversation`; make `app.py` thin UI; add unit tests with mocked LLM | Same user-visible behavior; T0–T12 pass; `app.py` reduced to UI wiring |
| **P2** | Agent orchestration upgrade | Introduce LangGraph state machine: classify/route → tool loop → citation check → response; keep bounded iterations and fallback edge; add timeouts/backoff and configurable retries | Tool-call and failure scenarios covered by mocked tests; explicit graph state documented; no regressions |
| **P3** | Intent classification layer | Define `IntentClassifier` protocol; implement rules/LLM baseline; evaluate on labeled query set; prepare small IndoBERT dataset & training pipeline separately | Accuracy report vs baseline; classifier optional and lazy-loaded |
| **P4** | IndoBERT integration (optional/heavy) | Add isolated optional dependency group (`torch`, `transformers`); load quantized/ONNX model lazily or run in separate service; A/B compare with rule/LLM intent routing | Default app startup time/memory unaffected when disabled; measurable routing improvement |
| **P5** | Quality, observability, hardening | Retrieval score thresholds/hybrid search, citation verification pass, rate-limit UX, structured logs/metrics, dependency pinning, expand regression suite, update README/remove stale references | Reproducible deployment, >= baseline pass rate, documented operational runbook |

---

### Audit Summary

- **Active app:** one 653-line Streamlit file (`app.py`) with a genuine bounded iterative Gemini tool-calling loop, 3 tools, 34-doc/784-chunk prebuilt index, citation parsing, and a simple RAG fallback.
- **Index:** fully intact and aligned — 34 JSON/NPY pairs, 784 chunks, 3072-dim float32 normalized vectors, 10.25 MB, all mapped to 34 PDFs; **reusable without re-embedding**, but document names are not stored in the index and currently depend on untracked `raw_data/` (major deployment risk).
- **Key issues:** runtime doc-name dependency on `raw_data/`, ambiguous `baca_halaman` matching, fallback rewrite outside try, silent exception swallowing/no logging, unpinned dependencies, duplicated/stale notebook + `arsip/` code, missing `uji_prompt_v1.csv`, prompt-only guardrails.
- **Dependencies:** installed set is mutually compatible; `langgraph` already present transitively; six unpinned packages pose reproducibility risk; IndoBERT stack (`torch`/`transformers`) is heavy and not installed.
- **Constraints respected:** no files modified except this new report; `app.py`, `requirements.txt`, `index/`, and all existing files untouched; no installs; no live API calls; no secrets exposed.

**Awaiting further instructions before any implementation begins.**

---

## 9. Milestone 1 (P0) Implementation Update — Baseline Protection & Knowledge Identity

- **Date:** 2026-12-23
- **Scope:** P0 from this audit only (index protection, manifest, exact page lookup, error handling/logging, tests).
- **Not implemented (by constraint):** LangGraph orchestration, IndoBERT, Academic Planner, MCP, Streamlit UI redesign, `arsip/` deletion.

### 9.1 Implemented Changes

| Audit item | Change | Files |
|---|---|---|
| Protect existing index | No `.json`/`.npy` files modified or regenerated (verified `git diff -- path index` is empty for tracked files). Added offline validator covering pairing, schema, dimensions, dtype, normalization, manifest completeness, and optional PDF hash cross-check. | `tany/validation.py`, `scripts/validate_index.py` |
| B1 / manifest | Added persistent `index/manifest.json` (new file, schema v1) mapping all 34 index hashes to verified `doc_id` (D001–D034), original `filename`, `title` (= PDF stem, not invented), `category` from `raw_data` folder, `pages`, and `chunk_count`. Generated from existing PDFs + index; `raw_data/` is no longer read at runtime. Missing manifest entries are marked `UNKNOWN` / `Dokumen <hash>` with a warning log. Added reproducible builder with `--check` mode. | `index/manifest.json`, `scripts/build_manifest.py`, `tany/knowledge.py` |
| B2 / page lookup | Replaced substring matching in `baca_halaman` with `Gudang.resolve_document()` + `Gudang.baca_halaman()`: exact case-insensitive match only against `doc_id`, `filename`, `title`, or filename stem; rejects ambiguous/multiple matches; validates positive integer pages against manifest pages and available chunks; merges only chunks of the same `doc_hash` and page; appends citation once preserving order. | `tany/knowledge.py`, `app.py` |
| B3 / fallback rewrite | Query rewrite is now inside `buat_pertanyaan_mandiri()` with `try/except`; on failure logs a warning and falls back to the original question instead of failing the whole fallback path. | `tany/fallback.py` |
| B4 / silent swallowing | Added structured JSON logging (`tany.*` loggers): agent failure before fallback, tool execution failures, fallback rewrite/structured-output failures, rate-limit/UI failures, index config errors, manifest issues. API keys/secrets are never logged. | `tany/logging_utils.py`, `app.py` |
| B10 / internal leakage | Tool exceptions are logged with traceback internally; the LLM receives only a generic safe message. | `app.py` |
| Index mismatch | Loader detects missing index dir, missing files for configured embedding slug, missing `.npy` pairs, unreadable files, and JSON/NPY row mismatches; logs structured error, records `Gudang.config_error`, and user UI keeps safe "indeks belum tersedia" message. | `tany/knowledge.py`, `app.py` |
| B13 (partial) | Non-UI logic extracted into `tany/` modules so it can be tested without Streamlit. UI markup unchanged. | `tany/` |
| Citations | Citation extraction/mapping moved to pure helpers preserving sorted unique numbering and source order. | `tany/citations.py`, `app.py` |
| Tests | Added 26 new unit tests using mocks for all external API calls. | `tests/test_index.py`, `tests/test_behavior.py`, `tests/test_app_baseline.py` |

### 9.2 Test Results

Executed on 2026-12-23 with repo `.venv` (Python 3.13.0):

- `.venv\Scripts\python.exe -m unittest discover -s tests` → **26 tests, OK** (exit code 0). Covers: JSON/NPY alignment (34 pairs), dimension 3072, float32, normalization, manifest completeness (34/34 verified, no unknowns), specific mapping (`0ad4d0fda592 → D021`), identity resolution without `raw_data` (temp index copy), exact page matching by ID/title/filename/case, substring rejection, invalid page rejection, no cross-document merging, citation extraction/mapping, fallback rewrite failure, fallback structured-output failure, slug mismatch config error, headless `app.py` import with dummy API key.
- `.venv\Scripts\python.exe scripts\validate_index.py --raw-data raw_data` → **OK** (34 documents, 784 chunks, 3072 dims, 34 manifest entries).
- `.venv\Scripts\python.exe scripts\validate_index.py` (no raw_data) → **OK** with warning that raw_data was absent.
- `.venv\Scripts\python.exe scripts\build_manifest.py --check` → manifest up to date (34 documents).
- `git diff --name-only -- index` → empty (existing index files untouched; only new `index/manifest.json` added).
- `app.py` headless import with dummy `GEMINI_API_KEY` → loads 34 documents / 784 chunks, 3 tools present (`cari_dokumen`, `daftar_dokumen`, `baca_halaman`), source label `D021 - SOP Pelaksanaan Seminar Kerja Praktek Studi Literatur hlm. 1`.

### 9.3 Remaining Known Issues (deferred, not P0)

- B6: embedding retry still sleeps 20 s in request path; no timeout/backoff for chat LLM calls.
- B7: agent-mode sources can still show duplicate source lines for different `[n]` referencing the same page (citation semantics preserved).
- B8: `bersihkan()` marker truncation edge case unchanged.
- B9: module-global `_pakai_task_type` remains shared across sessions.
- B11: fixed `k=5` retrieval without score threshold/metadata filters unchanged.
- B12: stale README/notebook/`arsip/` and missing `uji_prompt_v1.csv` unchanged.
- B13: Streamlit UI still lives inline in `app.py`; only core logic was extracted.
- B14: no CI workflow yet; tests run manually via `unittest`.
- Live Gemini calls (quality, real retrieval relevance, end-to-end agent loop) remain **UNVERIFIED**; all tests mock external APIs.
- Dependency pins unchanged by constraint.
- PDF text extraction quality issues remain (unchanged index).
