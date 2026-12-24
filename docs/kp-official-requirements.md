# Tany.AI — Official KP Requirements Mapping (Milestone 4.5)

- **Date:** 2026-12-24
- **Scope:** Extract, structure, and verify official Kerja Praktik (KP) requirements from the existing indexed knowledge base only.
- **Boundary:** No readiness assessment, eligibility decision, task/timeline generation, new workflow, new LLM agent, database, UI change, embedding regeneration, or index/manifest modification.

---

## 1. Sources Inspected

All 34 manifest documents were keyword-scanned from indexed JSON chunks (no `raw_data/` at runtime) for variants of `Kerja Praktik/Praktek`, `KP`, `Magang`, `internship`, and `praktik`.

### Primary official KP sources

| Doc ID | Official title | Pages used | Role |
|---|---|---|---|
| D001 | D001 - SOP Pelaksanaan Kerja Praktek dan Studi Literatur | 2 | Pelaksanaan KP: durasi, log book, laporan akhir, monitoring |
| D017 | D017 - SOP Pendaftaran Seminar Kerja PraktekStudi Literatur | 2 | Persyaratan pendaftaran seminar KP/SL |
| D021 | D021 - SOP Pelaksanaan Seminar Kerja Praktek Studi Literatur | 2–3 | Pelaksanaan seminar, finalisasi laporan, berkas penilaian |
| D026 | D026 - SOP Persiapan dan Pendaftaran Kerja Praktek | 2–3 | Persiapan dan pendaftaran KP |
| D034 | D034 - SK Standar Pelayanan Tahun 2026 | 14, 36 | Standar layanan surat izin KP/PKL/Magang dan pendaftaran seminar KP/SL |

D017 requirements for seminar registration are corroborated by D034 hlm. 36 (Standar Pelayanan 2026). D026 is the main source for registration timing and proposal preparation.

### Relevant but non-KP / excluded as requirement sources

| Doc ID | Finding |
|---|---|
| D023 | SOP Magang dan Penelitian MBKM — governs MBKM internship, not regular KP; contains `Mahasiswa minimal semester 7` for MBKM. |
| D024 | SOP Pelaksanaan dan Konversi Nilai MBKM — MBKM grading, no KP rule. |
| D022 | SOP Pengambilan Matakuliah MBKM — MBKM course rules, no KP rule. |
| D028 | Juknis MBKM Jurusan Teknik Informatika — includes MBKM Magang/Praktik Kerja rules; page 24 says start semester 5, which conflicts with D023 page 2 (semester 7). This is MBKM, not regular KP. |
| D033 | Pedoman Akademik 2025 — general academic and MBKM provisions; no explicit KP eligibility rule found. |
| D031 | Kalender Akademik 2026/2027 — no explicit KP registration/seminar schedule found. |
| D002, D027, D029, D030 | Only incidental/boilerplate mentions of KP or `praktik` (e.g., TA seminar prerequisites referring to passing KP), no standalone KP eligibility rule. |

No original source documents were modified.

---

## 2. Generic Requirement Model

`planner/requirements.py` (workflow-independent, no KP-specific fields):

- Enums: `RequirementType` (`eligibility`, `document`, `procedure`, `deadline`, `duration`, `assessment`, `service`, `other`), `VerificationStatus` (`verified`, `unverified`, `conflicting`, `outdated`), `RequirementClassification` (`mandatory`, `optional`, `conditional`).
- `Requirement` (frozen Pydantic model): `requirement_id`, `workflow_id`, `title`, `description`, `requirement_type`, `verification_status`, `classification`, `applicable_conditions`, `evidence_source`, `document_id`, `document_title`, `page_number`, `original_excerpt`, `notes`.
- Validation rules:
  - `verified` requires non-empty `evidence_source`, `document_id`, `document_title`, `page_number`, and `original_excerpt`;
  - non-verified records cannot be `mandatory`;
  - `conditional` records must have `applicable_conditions`.
- `validate_requirement_provenance(requirement, gudang)` checks document resolution, title match, valid page through `Gudang.baca_halaman`, and that the excerpt exists on that page after whitespace/case normalization.

KP-specific data lives only in `planner/workflows/kp_requirements.py`.

---

## 3. Verified Official KP Requirements (17)

All records have `workflow_id="kp"`, `verification_status="verified"`, and valid document/page/excerpt provenance.

| Requirement ID | Title | Classification | Type | Source | Excerpt / evidence |
|---|---|---|---|---|---|
| `kp_registration_window` | Jadwal pendaftaran KP | mandatory | deadline | D026 hlm. 2 | `Pendaftaran dilakukan tgl 1 s/d 10 setiap bulan` |
| `kp_initial_guidance` | Bimbingan awal dengan calon dosen/instansi | mandatory | procedure | D026 hlm. 2 | `Melakukan bimbingan awal dengan calon dosen/instansi KP` |
| `kp_proposal_template` | Penyusunan proposal KP sesuai template | mandatory | document | D026 hlm. 2 | `Proposal dibuat oleh mahasiswa sesuai template` |
| `kp_proposal_and_cover_letter_submission` | Pengajuan proposal KP dan surat pengantar ke instansi | mandatory | procedure | D026 hlm. 3 | `Pengajuan proposal KP dan surat pengantar ke instansi` |
| `kp_acceptance_letter_archive` | Arsip surat penerimaan KP | conditional (after institution issues acceptance letter) | document | D026 hlm. 3 | `Penerimaan KP Surat penerimaan KP ... Surat penerimaan diarsipkan` |
| `kp_max_duration_three_months` | Durasi maksimum pelaksanaan KP | mandatory | duration | D001 hlm. 2 | `Melaksanakan kerja praktek Prosedur, alat, dan bahan Maksimum 3 Bulan` |
| `kp_logbook_weekly` | Pengisian log book KP setiap minggu | mandatory | procedure | D001 hlm. 2 | `Pengisian Log Book Kerja ... Setiap minggu` |
| `kp_final_report_two_weeks` | Pembuatan laporan akhir KP | mandatory | deadline | D001 hlm. 2 | `Pembuatan laporan akhir Buku Logbook dan Hasil KP 2 Minggu` |
| `kp_permit_request_form_sipandu` | Formulir permohonan surat izin KP/PKL/Magang | conditional (when requesting the permit letter) | document | D034 hlm. 14 | `Mengisi formulir permohonan surat pada link berikut: Link SIPANDU.` |
| `kp_seminar_online_registration` | Pendaftaran seminar KP/SL secara online | mandatory | procedure | D017 hlm. 2 | `Melakukan pendaftaran secara online di laman pendaftaran` |
| `kp_seminar_draft_report_approved` | Draft laporan KP/SL disetujui pembimbing | mandatory | document | D017 hlm. 2 (corroborated D034 hlm. 36) | `Draft Laporan KP/SL yang disetujui pembimbing` |
| `kp_seminar_completion_certificate_optional` | Sertifikat penyelesaian KP/SL (opsional) | optional | document | D017 hlm. 2 (corroborated D034 hlm. 36) | `Sertifikat Penyelesaian KP/SL (opsional)` |
| `kp_seminar_logbook_signed_complete` | Log book/jurnal KP lengkap dan ditandatangani | mandatory | document | D017 hlm. 2 (corroborated D034 hlm. 36) | `Log Book / Jurnal yg sdh dittd lengkap` |
| `kp_seminar_completion_letter` | Surat keterangan telah menyelesaikan KP | mandatory | document | D017 hlm. 2 (corroborated D034 hlm. 36) | `Surat keterangan telah menyelesaikan KP` |
| `kp_seminar_presentation_preparation` | Persiapan presentasi seminar KP | mandatory | procedure | D021 hlm. 2 | `Mempersiapkan presentasi sesuai jadwal` |
| `kp_seminar_final_report_one_week` | Finalisasi laporan KP dalam 1 pekan | mandatory | deadline | D021 hlm. 2 | `Finalisasi draft laporan menjadi laporan KP ... 1 pekan` |
| `kp_seminar_assessment_file_one_week` | Kelengkapan berkas penilaian KP dalam 1 pekan | mandatory | document | D021 hlm. 3 | `Melengkapi berkas penilaian KP dari Instansi / Perusahaan ... 1 pekan ... Upload ke sistem (google drive), print out ke admin jurusan` |

Notes:
- `kp_seminar_assessment_file_one_week` note records that D001 hlm. 2 mentions `form penilaian instansi (jika ada)`; no claim beyond the SOP text is made.
- `kp_seminar_completion_certificate_optional` is explicitly optional in both D017 and D034.

---

## 4. Supporting Procedural Information (Verified, Not Mandatory)

Stored separately in `KP_SUPPORTING_INFORMATION` and excluded from `get_kp_requirements()`:

| ID | Finding | Source |
|---|---|---|
| `kp_support_monitoring_every_two_weeks` | Monitoring dan evaluasi dilaksanakan setiap 2 minggu sekali | D001 hlm. 2 |
| `kp_support_institution_evaluation_output` | Evaluasi/pengujian instansi menghasilkan Sertifikat KP atau surat keterangan telah melaksanakan KP | D001 hlm. 2 |
| `kp_support_seminar_schedule_timeline` | Penetapan jadwal ujian, surat tugas penguji, dan pengumuman paling lama 5 hari kerja | D034 hlm. 36 |

---

## 5. Unverified and Conflicting Candidates (Not Official KP Requirements)

Stored separately in `KP_REQUIREMENT_CANDIDATES`; all are `conditional` and never `mandatory`:

| ID | Status | Finding / gap | Provenance |
|---|---|---|---|
| `kp_candidate_minimum_sks` | unverified | No official indexed KP document states a minimum completed SKS threshold. | None |
| `kp_candidate_minimum_semester_regular` | unverified | No official indexed KP document states a minimum semester for regular KP. | None |
| `kp_candidate_minimum_gpa` | unverified | No official indexed KP document states a minimum GPA/IPK. | None |
| `kp_candidate_prerequisite_courses` | unverified | No official indexed KP document lists mandatory prerequisite courses. | None |
| `kp_candidate_mbkm_magang_minimum_semester` | conflicting | D028 hlm. 24 says MBKM Magang/Praktik Kerja starts semester 5; D023 hlm. 2 says `Mahasiswa minimal semester 7`. Applies to MBKM pathway, not regular KP. Not resolved by guessing. | D028 hlm. 24; conflict noted in `notes` with D023 hlm. 2 |

Candidate student-context fields in `planner/kp_context.py` (`program_study`, `current_semester`, `completed_sks`, `gpa`, `prerequisite_courses`, etc.) remain `verified_requirement=False` and were not converted into mandatory KP requirements.

No records were classified `outdated`: no explicit supersession or validity problem was established from the indexed documents. D034 (2026 service standard) corroborates D017 rather than contradicting it.

---

## 6. Retrieval Interface

`planner/workflows/kp_requirements.py` (also re-exported from `planner.workflows`):

```python
get_kp_requirements() -> list[Requirement]                  # verified official KP requirements only
get_kp_supporting_information() -> list[Requirement]        # verified procedural context
get_kp_requirement_by_id(requirement_id) -> Requirement | None
get_kp_requirements_by_status(status) -> list[Requirement]  # verified / unverified / conflicting / outdated
```

`get_kp_requirements_by_status("verified")` returns the same 17 records as `get_kp_requirements()`; supporting information is excluded from that pool. No readiness or student-context comparison is implemented.

---

## 7. Knowledge Gaps

1. **No official minimum SKS rule found** for regular KP in the indexed corpus.
2. **No official minimum semester rule found** for regular KP; MBKM sources conflict (D028 vs D023) and apply to the MBKM pathway.
3. **No official minimum GPA/IPK rule found** for KP.
4. **No official prerequisite course list found** for KP.
5. **No explicit KP calendar dates** in D031 for registration/seminar; SOP D026 only gives recurring registration window dates 1–10 each month.
6. **Document completeness** is defined for seminar registration (D017/D034) and proposal preparation (D026), but an official checklist of all possible administrative forms beyond those documents was not found.
7. **Indexed OCR text** contains flattened/garbled layout text (e.g., `dittd`, combined table cells); excerpts are faithful substrings of indexed page text, not re-typeset originals.

---

## 8. Tests and Integrity

Added `tests/test_kp_requirements.py` (15 tests) covering:
- generic requirement model validation and missing-provenance rejection;
- conditional condition enforcement and non-mandatory rule for unverified/conflicting records;
- verified provenance validation against live index (document, title, page, excerpt);
- invalid document/page reference and wrong-title rejection;
- excerpt-not-on-page rejection;
- status retrieval/classification and ID uniqueness;
- conflicting MBKM candidate source preservation in notes;
- no conversion of candidate student-context fields into mandatory KP requirements;
- supporting info separation;
- generic model independence from KP-specific fields/text.

Full suite command:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Result: **109 tests, 109 passed, 0 failed, 0 skipped, 0 errors (6.992 s, exit 0)**.

Integrity:
- `git diff --name-only -- index`: empty.
- `scripts/build_manifest.py --check`: `Manifest up to date (34 documents).`
- No embedding regeneration, index JSON/NPY changes, manifest edits, source document edits, or UI/workflow changes.

---

## 9. Conclusion

**PASS** — official KP requirements are represented structurally with document/page provenance, verified records are separated from supporting information and unverified/conflicting candidates, candidate student context is not promoted to mandatory rules, retrieval is isolated in the KP workflow domain, and the full regression suite passes with index/manifest unchanged.
