# Tany.AI — Milestone 1.5 Live Integration Smoke Test

- **Date:** 2026-12-23 (local run ~23:45)
- **Scope:** Live verification of embedding retrieval and Gemini agent path after Milestone 1.
- **Constraints honored:** No source code, model/API configuration, index JSON/NPY, or manifest files were modified. No API key or secret was printed. No files deleted. Existing document/page data unchanged.
- **Cost confirmation:** User explicitly approved proceeding with live API calls before any request was sent.

---

## 1. Environment Readiness

| Item | Result |
|---|---|
| `.env` file present | Yes |
| `GEMINI_API_KEY` present | Yes (value not printed) |
| `GEMINI_EMBED_MODEL` env override | Not set |
| Effective chat model | `gemini-3.1-flash-lite` (existing config) |
| Effective embedding model | `models/gemini-embedding-001` (existing default) |
| Index manifest present | Yes (`index/manifest.json`) |
| Index JSON pairs | 34 |
| App import (headless, real env) | OK — 6.575 s; loaded 34 documents / 784 chunks; `config_error = None` |

No API key, secret, or credential material is included in this report.

---

## 2. Embedding Test Result

| Field | Value |
|---|---|
| Query | `Bagaimana prosedur pengajuan cuti kuliah?` |
| Call path | `app.embed_pertanyaan()` → `GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001")` |
| Status | **PASS** |
| Latency | 1.283 s |
| Shape | `[3072]` |
| Dtype | `float32` |
| Vector norm | 1.000000 |
| Matches current index dimension (3072) | **Yes** |

---

## 3. Retrieval Test Result

| Field | Value |
|---|---|
| Query | `Bagaimana prosedur pengajuan cuti kuliah?` |
| Call path | `app.retrieve(question, k=5)` (cosine similarity over existing 784 × 3072 index) |
| Status | **PASS** |
| Latency | 0.408 s |
| Results returned | 5 |

| Rank | Source (`sumber`) | Doc ID | Page | Score | Preview |
|---|---|---|---|---|---|
| 1 | `D009 - SOP Pengajuan Cuti Kuliah hlm. 2` | D009 | 2 | 0.7966 | Mahasiswa Jurusan TU Fakultas Dekan Universitas Persyaratan/Perlengkapan Waktu Ouput 1 Mengajukan permohonan cuti kuliah |
| 2 | `D034 - SK Standar Pelayanan Tahun 2026 hlm. 12` | D034 | 12 | 0.7845 | STANDAR PELAYANAN PENGAJUAN CUTI KULIAH UNTUK MAHASISWA ... |
| 3 | `D033 - Pedoman Akademik 2025 hlm. 43` | D033 | 43 | 0.7838 | ... Program sarjana sebanyak 30 sks ... |
| 4 | `D009 - SOP Pengajuan Cuti Kuliah hlm. 2` | D009 | 2 | 0.7814 | ... 2 minggu ... Surat Keterangan Cuti / SK Rektor ... |
| 5 | `D033 - Pedoman Akademik 2025 hlm. 43` | D033 | 43 | 0.7597 | Pedoman Akademik UIN SGD Bandung 33 ... |

Top result correctly identifies the official cuti kuliah SOP (`D009`, page 2), with supporting SK and academic guideline pages. Source titles resolved from `index/manifest.json` without reading `raw_data/` at runtime.

---

## 4. Gemini Agent Test Result

| Field | Value |
|---|---|
| Question | `Bagaimana prosedur pengajuan cuti kuliah?` |
| Call path | `app.jawab(question, [])` |
| Status | **PASS** |
| Execution mode | **agent** (fallback not invoked) |
| Tools called | `cari_dokumen("prosedur pengajuan cuti kuliah")` |
| Source citations returned | 5 (`[1]`–`[5]`) |
| Latency | **68.742 s** (includes Gemini tool-call turn + final answer turn) |
| Errors | None |

### Answer snapshot

The model answered in Indonesian with a structured procedure: requirements (30 SKS for sarjana / 8 SKS for magister-doktor, KTM, UKT receipt, transcript, application letter), deadline (at least 2 weeks before re-registration), steps (online form, DPA/Jurusan approval, faculty verification, university processing, SK issuance), and notes (UKT obligation during leave, maximum 2 semesters). This content is consistent with the retrieved D009/D034/D033 chunks.

---

## 5. Citation Verification

| Metric | Result |
|---|---|
| Citations found in answer | `[1]`, `[2]`, `[3]`, `[4]`, `[5]` |
| Source list parsed | 5 entries, all match `[n] <title> hlm. <page>` |
| All cited documents exist in manifest | **Yes** |
| All cited pages exist in manifest and index chunks | **Yes** |
| Citation-to-source mapping valid | **Yes** |

| # | Cited source | Doc ID | Page | Page verified in manifest + index |
|---|---|---|---|---|
| 1 | D009 - SOP Pengajuan Cuti Kuliah | D009 | 2 | Yes |
| 2 | D034 - SK Standar Pelayanan Tahun 2026 | D034 | 12 | Yes |
| 3 | D009 - SOP Pengajuan Cuti Kuliah | D009 | 2 | Yes |
| 4 | D033 - Pedoman Akademik 2025 | D033 | 43 | Yes |
| 5 | D033 - Pedoman Akademik 2025 | D033 | 43 | Yes |

Observed known issue (already recorded in audit B7): the same page appears under multiple citation numbers (`[1]` and `[3]` for D009 hlm. 2; `[4]` and `[5]` for D033 hlm. 43). All numbers map to valid existing pages; this is presentation duplication, not a broken citation.

---

## 6. Execution Mode

- **Agent path executed.** The tool-calling loop was entered and `cari_dokumen` was invoked by Gemini.
- **Fallback path NOT executed** (confirmed by runtime wrapper around `app.jawab_sederhana`; `mode = "agent"`).
- Embedding and retrieval calls succeeded live; no fallback or retry was triggered.

---

## 7. Latency Summary

| Step | Latency |
|---|---:|
| App import + index load | 6.575 s |
| Live embedding query | 1.283 s |
| Retrieval (embedding + cosine top-5) | 0.408 s |
| Gemini agent end-to-end (tool loop + final answer) | 68.742 s |

The agent path is slow (~69 s) and may risk Streamlit/cloud gateway timeouts; noted as a performance concern for future milestones (not a P0 failure).

---

## 8. Errors / Constraints Encountered

- No API errors, authentication errors, quota errors, or tool execution errors occurred.
- Streamlit bare-mode (`missing ScriptRunContext`) warnings appeared during headless execution; benign, does not affect results.
- Latency of the Gemini agent response is high (~69 s).
- Duplicate source lines for repeated page citations observed (known audit item B7).
- Live answer accuracy was verified for citation integrity and consistency with retrieved snippets; exhaustive content verification of every sentence against full PDF pages was not performed beyond the cited page/chunk checks.

---

## 9. Conclusion

**PASS**

- Environment configured and API key available without secret exposure.
- Live embedding works with the existing model and produces a 3072-dimensional normalized vector matching the current index.
- Live retrieval returns relevant official sources (top: `D009 - SOP Pengajuan Cuti Kuliah hlm. 2`).
- Live Gemini agent executes the tool-calling path (not fallback) and produces an answer with valid document and page citations all resolving through the manifest and index.
- No blocking errors; only performance (latency) and the pre-existing duplicate-citation presentation issue were observed.
