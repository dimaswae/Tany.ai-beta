# Tany.AI — Citation Integrity & Conversation Continuity (Milestone 3.6)

- **Date:** 2026-12-24
- **Scope:** Fix citation lifecycle across turns (dangling history-only citations and duplicate page citations).
- **Constraints honored:** No graph architecture redesign, no model/embedding/retrieval/top-k/tool-schema changes, no index JSON/NPY or manifest edits, no embedding regeneration, no Academic Planner/IndoBERT/MCP, no new dependencies, no UI redesign.

---

## 1. Root Cause Analysis

### Issue A — Dangling citation on history-only follow-up

Lifecycle before the fix:

1. `ui/chat.py` appended only `{"role": "assistant", "content": teks}`, where `teks` was the rendered answer plus `**Sumber:**` footer.
2. On the next turn, `tany/fallback.py::riwayat_ke_pesan()` stripped the footer via `bersihkan()` before sending history to the model. The model therefore saw prior `[1]` markers without their source metadata.
3. `agent/graph/nodes.py::finalization()` extracted markers and mapped them **only** against `sesi.terpakai` from the current turn.
4. When the model answered a follow-up from history without calling a tool, `sesi.terpakai` was empty (`len == 0`), so `extract_citation_numbers(teks, 0)` returned `[]`, `citations` was empty, but the answer still contained `[1]`. Streamlit rendered the marker with no matching source line.

### Issue B — Duplicate page citations (Audit B7)

`cari_dokumen` appends every retrieved chunk to `sesi.terpakai`. Multiple chunks can belong to the same document and page (e.g. `D009 hlm. 2` twice, `D033 hlm. 43` twice). `map_agent_sources()` mapped citation markers directly to raw list positions with no deduplication, producing repeated source rows for one document/page and leaving markers tied to different numbers for the same page.

---

## 2. Citation Lifecycle Design

```text
Tools (unchanged)          Graph state / finalization            UI history
cari_dokumen / baca_halaman -> sesi.terpakai (raw chunks)  ->  reconcile_agent_citations()
                                                               ├─ current source map [n]
                                                               ├─ validated history map [n]
                                                               └─ answer + citations + provenance
                                                                      │
ui/chat.py stores content + structured "sumber" metadata ────────────┘
```

- `agent/tools.py` remains unchanged (still appends raw chunks and numbers tool output as before).
- `agent/graph/nodes.py::finalization()` delegates to `tany/citations.py::reconcile_agent_citations()`.
- `GraphState` gains optional `citation_provenance` (populated by finalization; not part of the public `jawab()` return schema).
- `ui/chat.py` now stores `{"role": "assistant", "content": teks, "sumber": hasil["sumber"]}` in history. Rendered layout is unchanged. Older/footer-only histories remain supported.
- Public `jawab()` return keys and formats are unchanged: agent sources remain `"[n] <source>"` strings; fallback path is untouched.

---

## 3. Source Identity & Deduplication Strategy

`source_identity()` gives every source a stable tuple:

1. `("id:<doc_id>", page)` when document ID and page are present on the chunk (normal indexed chunks).
2. Otherwise `("<id-or-title>", page)` parsed from `"<title> hlm. <page>"`, normalizing a leading `D###` token from titles such as `"D009 - SOP ... hlm. 2"` to the same `id:d009` identity.
3. Fallback: normalized source text when no document/page can be derived.

Rules applied at finalization:

- Same document + same page → one identity, one cited source, all markers rewritten to the same new number.
- Same document + different pages → distinct identities and distinct numbers.
- Different documents → distinct identities even for the same page number.
- Final source list is ordered by first appearance in the answer and numbered sequentially `[1]..[k]`; all markers in the answer are rewritten consistently.
- Only sources actually referenced by the current answer are carried into the displayed source list.

---

## 4. Historical Citation Handling

Historical sources are read from prior assistant history messages:

- Preferred: structured `"sumber"` list stored by `ui/chat.py`.
- Fallback: `**Sumber:**` footer parsed from message content (supports older histories and manual history payloads; `*Alat yang dipakai:*` footer ends the block).
- Unnumbered fallback lines are assigned sequential numbers matching their display order.

Lookup order when resolving a marker `[n]` in the current answer:

1. Current-turn source `n` from `sesi.terpakai` (current turn numbering wins on collision).
2. Most recent prior assistant message that defines citation `n` and whose source validates against `Gudang.baca_halaman()`.
3. Otherwise the marker is removed.

Each source's originating turn is tracked internally as `"current"` or `"history_turn_<message index>"` in `citation_provenance`. Historical sources are not copied wholesale: only history sources whose markers appear in the current answer are emitted. If historical metadata is missing or cannot be validated (unknown document/page or malformed source string), the marker is stripped rather than displayed dangling.

---

## 5. Validation Rules

Before the final response is returned:

- Only bracketed integer markers (`[n]`, whitespace-tolerant, including `0`/negative) are treated as citation markers.
- Every marker is checked against the current + validated historical source maps.
- Unknown/out-of-range/negative/zero integer markers are removed; leftover spacing before punctuation/two consecutive spaces is cleaned.
- Non-numeric brackets such as `[abc]` are not treated as citations and are left untouched.
- Historical sources are validated via exact `Gudang.baca_halaman(doc, page)`; failures (unknown doc, page not in manifest/index, invalid page type) invalidate the historical source and remove its marker.
- The displayed source list contains exactly the unique sources referenced by the final answer; no source is fabricated.

Known boundary: malformed non-integer citation-like forms (e.g. `[1,2]`, `[1`) are not interpreted; they remain as written. Numeric integers only are managed.

---

## 6. Tests

New file: `tests/test_citation_integrity.py` (14 tests).

Covered scenarios:

1. Normal answer with citations.
2. History-only follow-up reusing previous citations (footer history).
3. Follow-up with no historical sources (marker removed).
4. Missing or invalid historical source metadata (marker removed, no fabricated source).
5. Duplicate document/page consolidated.
6. Same document with different pages kept distinct.
7. Multiple documents with duplicate and unique pages consolidated and renumbered.
8. Citation renumbering by first appearance.
9. Malformed/unknown markers handled safely (`[0]`, `[-1]`, `[99]` removed; `[abc]` preserved).
10. Empty source list removes all markers.
11. Multi-turn citation continuity using structured history metadata.
12. Source identity with doc_id + page and title parsing.
13. Provenance distinguishes current vs historical turn.
14. Historical sources are only carried when referenced (not blindly copied).

Full suite result:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

**Ran 54 tests — OK (0 failures, 0 errors), exit 0, 29.524 s.**
(40 pre-existing tests + 14 new citation-integrity tests.)

---

## 7. Remaining Limitations

- Ambiguous marker colliding between current and historical numbering resolves to the current-turn source (documented priority). If the model intends a historical source with the same number while also invoking tools, it can reference the current source instead.
- History lookup supports only the most recent message defining `n`; invalid metadata in that message drops the marker rather than searching older turns.
- Fallback path (`jawab_sederhana`) retains its original source formatting (no `[n]` prefix) and was not changed; its `nomor_sumber` path already filters to valid indices.
- Non-integer malformed markers like `[1,2]` are not rewritten or removed.
- Provenance is tracked in graph state/logs (`citation_provenance`), not rendered in the UI.
- Pre-existing deferred debt (embedding retry sleep, global `_pakai_task_type`, variable live latency, README staleness, etc.) is unchanged.

---

## 8. Conclusion

**PASS** — history-only follow-ups no longer display unresolved numeric citation markers; valid historical citations are reused after validation; duplicate document/page sources are consolidated with consistent renumbering; all 54 tests pass; index and manifest remain untouched.
