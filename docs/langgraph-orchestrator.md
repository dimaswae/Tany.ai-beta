# Tany.AI — LangGraph Orchestrator Foundation (Milestone 3 / P2)

## Graph Architecture

A single LangGraph `StateGraph` orchestrates one user turn inside `agent/graph/`:

```text
START -> initialize -> agent -> route_after_agent
                                  ├── "tools"        -> tools -> agent
                                  ├── "finalization" -> finalization -> END
                                  └── "fallback"     -> fallback -> END
```

Files:
- `agent/graph/__init__.py` — exports `GraphState`, `build_graph`, `run_graph`.
- `agent/graph/state.py` — minimal `TypedDict` state schema.
- `agent/graph/nodes.py` — node functions (`initialize`, `agent`, `tools`, `finalization`, `fallback`) and `route_after_agent`.
- `agent/graph/workflow.py` — `build_graph()` and `run_graph()`.

`agent/runner.py::jawab()` delegates to `run_graph()` and preserves the existing return keys (`jawaban`, `sumber`, `alat`) plus `execution_mode`. `ui/chat.py` and `app.py` have no LangGraph imports.

## State Schema (`GraphState`)

| Field | Type | Purpose |
|---|---|---|
| `user_input` | `str` | Current user question. |
| `conversation_history` | `list` | Prior chat messages from Streamlit session. |
| `messages` | `list` | LangChain message list (`SystemMessage`, history, `HumanMessage`, `AIMessage`, `ToolMessage`). |
| `retrieved_knowledge` | `list[dict]` | Chunks/pages retrieved during this turn. |
| `tool_results` | `list[str]` | Formatted tool-call trace strings (`cari_dokumen(...)`, etc.). |
| `citations` | `list[str]` | Mapped source strings. |
| `execution_mode` | `str` | `"agent"` or `"fallback"`. |
| `error` | `str \| None` | Internal error string triggering fallback routing. |
| `final_response` | `str` | Final answer text returned to the UI. |
| `iterations` | `int` | Agent step counter enforcing `maks_langkah`. |
| `start_time` | `float` | `perf_counter()` timestamp for total latency logging. |

## Node Responsibilities & Routing

- **`initialize`**: builds initial message list using `riwayat_ke_pesan()`, resets per-turn counters/lists, records `start_time`.
- **`agent`**: lazily binds the three existing tools (`cari_dokumen`, `daftar_dokumen`, `baca_halaman`) once per turn and invokes Gemini. Once `iterations >= maks_langkah`, asks the unbound LLM for a final answer without tools. Exceptions are logged and recorded in `error`.
- **`route_after_agent`**: routes to `fallback` on error or empty text; routes to `tools` when `tool_calls` are present and `iterations <= maks_langkah`; otherwise routes to `finalization`.
- **`tools`**: executes each requested tool via `agent/tools.py`, logs internal failures, returns safe error strings to the LLM without exposing secrets/stack traces, and appends `ToolMessage`s.
- **`finalization`**: extracts and maps `[n]` citations via `tany.citations`, sets `execution_mode="agent"`.
- **`fallback`**: invokes `tany.fallback.jawab_sederhana_core()` and sets `execution_mode="fallback"`.

## Timing Instrumentation

Structured JSON logs (no API keys or sensitive user content):
- `graph_initialize` (`duration_ms`)
- `graph_llm_invoke` (`iteration`, `duration_ms`)
- `graph_tools_execute` (`tool_count`, `duration_ms`)
- `graph_finalization` (`execution_mode`, `duration_ms`, `total_ms`)
- `graph_fallback` (`execution_mode`, `duration_ms`, `total_ms`)

## Dependency Changes

- `langgraph==1.2.25` was **already installed** in `.venv` (pulled in by `langchain==1.4.9`). Added explicitly to `requirements.txt`. No packages were upgraded or newly installed.

## Test Results

- `test_langgraph.py` (9 tests): graph compilation, no-tool response, single tool call + citations, sequential multi-tool calls, safe tool failure, Gemini failure → fallback, empty response → fallback, max iteration limit, conversation history preservation.
- Full regression suite: `test_app_baseline.py`, `test_behavior.py`, `test_index.py`, `test_modularization.py`, `test_langgraph.py`.

## Known Limitations

- No Academic Planner workflow, KP-specific logic, IndoBERT, or MCP implemented.
- No live Gemini API test run in this milestone.
- `index/` and `index/manifest.json` remain untouched.
