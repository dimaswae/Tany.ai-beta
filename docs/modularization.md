# Tany.AI — Modularization Guide (Milestone 2 / P1)

## Before / After Architecture

### Before (Milestone 1 / 1.5)
- `app.py` (602 lines) combined:
  - secret loading, model/prompt config, and logging init
  - Gemini LLM and embedding initialization + cosine retrieval
  - `Sesi` and the three LangChain tools (`cari_dokumen`, `daftar_dokumen`, `baca_halaman`)
  - agent tool-calling loop, fallback routing, and citation assembly
  - all Streamlit layout, CSS, chat history, suggestions, and footer
- `tany/` held core knowledge/citation/fallback/validation/logging modules.

### After (Milestone 2)
- `app.py` (113 lines) is a thin entry point: loads `.env`, configures logging, resolves secrets, caches `Gudang`, exposes thin backward-compatible wrappers, and calls `ui.chat.render_app(jawab)`.
- `agent/` owns Gemini client initialization, tool definitions, tool execution loop, conversation handling, and agent/fallback routing.
- `ui/` owns Streamlit presentation, CSS, and chat interaction.
- `tany/` remains unchanged and owns knowledge retrieval/loading, citations, fallback core, validation, and logging.
- `planner/` is an empty placeholder package for the future Academic Planner.

## Module Responsibilities

| Module | Responsibility |
|---|---|
| `app.py` | Thin Streamlit entry point and backward-compatible bindings (`GUDANG`, `buat_alat`, `Sesi`, `jawab`, `jawab_sederhana`, `retrieve`, etc.). |
| `agent/config.py` | `MODEL`, `MAKS_LANGKAH`, `DEFAULT_EMBED_MODEL`, `PROMPT_SISTEM`, and `get_secret()`. |
| `agent/llm.py` | `get_llm()`, `get_emb()`, `embed_pertanyaan()`, and cosine `retrieve()`. |
| `agent/tools.py` | `Sesi` state holder and `buat_alat()` defining `cari_dokumen`, `daftar_dokumen`, and `baca_halaman`. |
| `agent/runner.py` | `jalankan_agen()`, `jawab_sederhana()`, and `jawab()` with fallback routing and citation mapping. |
| `agent/__init__.py` | Public exports for the `agent` package. |
| `ui/styles.py` | `CUSTOM_CSS` extracted verbatim from `app.py`. |
| `ui/chat.py` | `SUGGESTED_QUESTIONS`, `proses_pertanyaan()`, and `render_app()`. |
| `ui/__init__.py` | Public exports for the `ui` package. |
| `planner/__init__.py` | Empty placeholder package for future Academic Planner work. |
| `tany/*` | Unchanged from Milestone 1 (`knowledge.py`, `citations.py`, `fallback.py`, `validation.py`, `logging_utils.py`). |

## Import / Dependency Relationships

```text
app.py
 ├── agent (config, llm, tools, runner)
 │    └── tany (knowledge, citations, fallback, logging_utils)
 ├── ui (chat, styles)
 │    └── tany (logging_utils)
 └── tany (knowledge, logging_utils)

planner/  (placeholder; no imports yet)
```

- Dependencies flow strictly downward: `app.py` -> `{agent, ui}` -> `tany`.
- No circular imports exist between `agent/`, `ui/`, `tany/`, or `planner/`.
- No new dependencies were added to `requirements.txt`.

## Files Created, Moved, or Modified

### Created
- `agent/__init__.py`
- `agent/config.py`
- `agent/llm.py`
- `agent/tools.py`
- `agent/runner.py`
- `ui/__init__.py`
- `ui/styles.py`
- `ui/chat.py`
- `planner/__init__.py`
- `tests/test_modularization.py`
- `docs/modularization.md`

### Modified
- `app.py` (reduced from 602 lines to 113 lines)
- `docs/implementation-log.md`

### Untouched
- `index/` (all 34 JSON/NPY pairs and `index/manifest.json`)
- `tany/` (no edits needed)
- `requirements.txt`
- Existing Gemini model (`gemini-3.1-flash-lite`) and embedding model (`models/gemini-embedding-001`)

## Regression Test Results

Command: `.venv\Scripts\python.exe -m unittest discover -s tests -v`

- **Result:** `Ran 31 tests in 15.545s` — **OK** (exit 0)
- Includes:
  - `test_app_baseline.py` (2 tests): headless `app` import with dummy key, 34 docs, 784 chunks, 3 tools, embedding-slug mismatch handling.
  - `test_behavior.py` (8 tests): citation extraction/mapping and fallback error handling.
  - `test_index.py` (16 tests): index integrity, manifest completeness, identity without `raw_data`, exact page lookup.
  - `test_modularization.py` (5 tests): package imports, config preservation, tool names/invocation, mocked agent execution with citations, fallback on agent failure, empty-index handling.

## Known Limitations

- Live Gemini API calls were not re-run during refactoring; mocked regression tests verify execution paths.
- `agent/llm.py` retains the existing module-global `_pakai_task_type` and 20s retry sleep to preserve exact baseline behavior.
- No LangGraph orchestration, IndoBERT, MCP, or Academic Planner logic has been introduced.
