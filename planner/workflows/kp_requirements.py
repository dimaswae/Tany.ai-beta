"""Official Kerja Praktik (KP) requirement dataset isolated inside the KP workflow."""

from __future__ import annotations

from planner.requirements import (
    Requirement,
    RequirementClassification,
    RequirementType,
    VerificationStatus,
)

_SOP = "official_academic_sop_fst"
_SP = "official_service_standard_fst_2026"
_MBKM = "official_mbkm_guideline_ti"

_TITLE_D001 = "D001 - SOP Pelaksanaan Kerja Praktek dan Studi Literatur"
_TITLE_D017 = "D017 - SOP Pendaftaran Seminar Kerja PraktekStudi Literatur"
_TITLE_D021 = "D021 - SOP Pelaksanaan Seminar Kerja Praktek Studi Literatur"
_TITLE_D026 = "D026 - SOP Persiapan dan Pendaftaran Kerja Praktek"
_TITLE_D028 = "D028 - Juknis MBKM"
_TITLE_D034 = "D034 - SK Standar Pelayanan Tahun 2026"

# Verified official KP requirements only (every record has document + page provenance).
KP_REQUIREMENTS: tuple[Requirement, ...] = (
    Requirement(
        requirement_id="kp_registration_window",
        workflow_id="kp",
        title="Jadwal pendaftaran KP",
        description=(
            "Pendaftaran Kerja Praktek dilakukan pada tanggal 1 sampai 10 setiap bulan."
        ),
        requirement_type=RequirementType.DEADLINE,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.MANDATORY,
        evidence_source=_SOP,
        document_id="D026",
        document_title=_TITLE_D026,
        page_number=2,
        original_excerpt="Pendaftaran dilakukan tgl 1 s/d 10 setiap bulan",
        notes="Batas waktu pendaftaran pada SOP Persiapan dan Pendaftaran KP.",
    ),
    Requirement(
        requirement_id="kp_initial_guidance",
        workflow_id="kp",
        title="Bimbingan awal dengan calon dosen/instansi",
        description=(
            "Mahasiswa melakukan bimbingan awal dengan calon dosen/instansi KP "
            "sebagai bagian dari prosedur persiapan dan pendaftaran KP."
        ),
        requirement_type=RequirementType.PROCEDURE,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.MANDATORY,
        evidence_source=_SOP,
        document_id="D026",
        document_title=_TITLE_D026,
        page_number=2,
        original_excerpt="Melakukan bimbingan awal dengan calon dosen/instansi KP",
    ),
    Requirement(
        requirement_id="kp_proposal_template",
        workflow_id="kp",
        title="Penyusunan proposal KP sesuai template",
        description="Mahasiswa membuat proposal KP sesuai template proposal KP.",
        requirement_type=RequirementType.DOCUMENT,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.MANDATORY,
        evidence_source=_SOP,
        document_id="D026",
        document_title=_TITLE_D026,
        page_number=2,
        original_excerpt="Proposal dibuat oleh mahasiswa sesuai template",
    ),
    Requirement(
        requirement_id="kp_proposal_and_cover_letter_submission",
        workflow_id="kp",
        title="Pengajuan proposal KP dan surat pengantar ke instansi",
        description="Proposal KP dan surat pengantar KP diajukan kepada instansi KP.",
        requirement_type=RequirementType.PROCEDURE,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.MANDATORY,
        evidence_source=_SOP,
        document_id="D026",
        document_title=_TITLE_D026,
        page_number=3,
        original_excerpt="Pengajuan proposal KP dan surat pengantar ke instansi",
    ),
    Requirement(
        requirement_id="kp_acceptance_letter_archive",
        workflow_id="kp",
        title="Arsip surat penerimaan KP",
        description=(
            "Surat penerimaan KP dari instansi diarsipkan sebagai bagian dari "
            "proses penerimaan KP."
        ),
        requirement_type=RequirementType.DOCUMENT,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.CONDITIONAL,
        applicable_conditions=["Setelah instansi KP menerbitkan surat penerimaan KP."],
        evidence_source=_SOP,
        document_id="D026",
        document_title=_TITLE_D026,
        page_number=3,
        original_excerpt=(
            "Penerimaan KP Surat penerimaan KP 1 Hari Surat penerimaan KP "
            "Surat penerimaan diarsipkan"
        ),
    ),
    Requirement(
        requirement_id="kp_max_duration_three_months",
        workflow_id="kp",
        title="Durasi maksimum pelaksanaan KP",
        description="Pelaksanaan kerja praktek berlangsung maksimum 3 bulan.",
        requirement_type=RequirementType.DURATION,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.MANDATORY,
        evidence_source=_SOP,
        document_id="D001",
        document_title=_TITLE_D001,
        page_number=2,
        original_excerpt=(
            "Melaksanakan kerja praktek Prosedur, alat, dan bahan Maksimum 3 Bulan"
        ),
    ),
    Requirement(
        requirement_id="kp_logbook_weekly",
        workflow_id="kp",
        title="Pengisian log book KP setiap minggu",
        description="Mahasiswa mengisi Log Book Kerja setiap minggu.",
        requirement_type=RequirementType.PROCEDURE,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.MANDATORY,
        evidence_source=_SOP,
        document_id="D001",
        document_title=_TITLE_D001,
        page_number=2,
        original_excerpt=(
            "Pengisian Log Book Kerja Buku Logbook 1 Hari Catatan kerja logbook "
            "Setiap minggu"
        ),
    ),
    Requirement(
        requirement_id="kp_final_report_two_weeks",
        workflow_id="kp",
        title="Pembuatan laporan akhir KP",
        description="Pembuatan laporan akhir KP dilakukan dalam waktu 2 minggu.",
        requirement_type=RequirementType.DEADLINE,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.MANDATORY,
        evidence_source=_SOP,
        document_id="D001",
        document_title=_TITLE_D001,
        page_number=2,
        original_excerpt=(
            "Pembuatan laporan akhir Buku Logbook dan Hasil KP 2 Minggu"
        ),
    ),
    Requirement(
        requirement_id="kp_permit_request_form_sipandu",
        workflow_id="kp",
        title="Formulir permohonan surat izin KP/PKL/Magang",
        description=(
            "Pengajuan Surat Izin Kerja Praktek/PKL/Magang dilakukan dengan "
            "mengisi formulir permohonan surat melalui link SIPANDU."
        ),
        requirement_type=RequirementType.DOCUMENT,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.CONDITIONAL,
        applicable_conditions=[
            "Saat mahasiswa mengajukan Surat Izin Kerja Praktek/PKL/Magang."
        ],
        evidence_source=_SP,
        document_id="D034",
        document_title=_TITLE_D034,
        page_number=14,
        original_excerpt="Mengisi formulir permohonan surat pada link berikut: Link SIPANDU.",
    ),
    Requirement(
        requirement_id="kp_seminar_online_registration",
        workflow_id="kp",
        title="Pendaftaran seminar KP/SL secara online",
        description=(
            "Pendaftaran Seminar Kerja Praktek/Studi Literatur dilakukan secara "
            "online melalui laman pendaftaran."
        ),
        requirement_type=RequirementType.PROCEDURE,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.MANDATORY,
        evidence_source=_SOP,
        document_id="D017",
        document_title=_TITLE_D017,
        page_number=2,
        original_excerpt="Melakukan pendaftaran secara online di laman pendaftaran",
    ),
    Requirement(
        requirement_id="kp_seminar_draft_report_approved",
        workflow_id="kp",
        title="Draft laporan KP/SL disetujui pembimbing",
        description=(
            "Persyaratan pendaftaran seminar mencakup draft Laporan KP/SL yang "
            "telah disetujui pembimbing."
        ),
        requirement_type=RequirementType.DOCUMENT,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.MANDATORY,
        evidence_source=_SOP,
        document_id="D017",
        document_title=_TITLE_D017,
        page_number=2,
        original_excerpt="Draft Laporan KP/SL yang disetujui pembimbing",
        notes="Dikuatkan oleh D034 hlm. 36.",
    ),
    Requirement(
        requirement_id="kp_seminar_completion_certificate_optional",
        workflow_id="kp",
        title="Sertifikat penyelesaian KP/SL (opsional)",
        description=(
            "Sertifikat Penyelesaian KP/SL merupakan persyaratan pendaftaran "
            "seminar yang bersifat opsional."
        ),
        requirement_type=RequirementType.DOCUMENT,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.OPTIONAL,
        evidence_source=_SOP,
        document_id="D017",
        document_title=_TITLE_D017,
        page_number=2,
        original_excerpt="Sertifikat Penyelesaian KP/SL (opsional)",
        notes="Dikuatkan oleh D034 hlm. 36.",
    ),
    Requirement(
        requirement_id="kp_seminar_logbook_signed_complete",
        workflow_id="kp",
        title="Log book/jurnal KP lengkap dan ditandatangani",
        description=(
            "Persyaratan pendaftaran seminar mencakup Log Book/Jurnal yang sudah "
            "ditandatangani lengkap."
        ),
        requirement_type=RequirementType.DOCUMENT,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.MANDATORY,
        evidence_source=_SOP,
        document_id="D017",
        document_title=_TITLE_D017,
        page_number=2,
        original_excerpt="Log Book / Jurnal yg sdh dittd lengkap",
        notes="Dikuatkan oleh D034 hlm. 36.",
    ),
    Requirement(
        requirement_id="kp_seminar_completion_letter",
        workflow_id="kp",
        title="Surat keterangan telah menyelesaikan KP",
        description=(
            "Persyaratan pendaftaran seminar mencakup surat keterangan telah "
            "menyelesaikan KP."
        ),
        requirement_type=RequirementType.DOCUMENT,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.MANDATORY,
        evidence_source=_SOP,
        document_id="D017",
        document_title=_TITLE_D017,
        page_number=2,
        original_excerpt="Surat keterangan telah menyelesaikan KP",
        notes="Dikuatkan oleh D034 hlm. 36.",
    ),
    Requirement(
        requirement_id="kp_seminar_presentation_preparation",
        workflow_id="kp",
        title="Persiapan presentasi seminar KP",
        description=(
            "Mahasiswa mempersiapkan presentasi sesuai jadwal dengan dokumen "
            "presentasi serta dokumen dan/atau alat pendukung."
        ),
        requirement_type=RequirementType.PROCEDURE,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.MANDATORY,
        evidence_source=_SOP,
        document_id="D021",
        document_title=_TITLE_D021,
        page_number=2,
        original_excerpt="Mempersiapkan presentasi sesuai jadwal",
    ),
    Requirement(
        requirement_id="kp_seminar_final_report_one_week",
        workflow_id="kp",
        title="Finalisasi laporan KP dalam 1 pekan",
        description=(
            "Setelah seminar, draft laporan difinalisasi menjadi laporan KP "
            "dalam waktu 1 pekan."
        ),
        requirement_type=RequirementType.DEADLINE,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.MANDATORY,
        evidence_source=_SOP,
        document_id="D021",
        document_title=_TITLE_D021,
        page_number=2,
        original_excerpt=(
            "Finalisasi draft laporan menjadi laporan KP Laporan KP 1 pekan laporan final"
        ),
    ),
    Requirement(
        requirement_id="kp_seminar_assessment_file_one_week",
        workflow_id="kp",
        title="Kelengkapan berkas penilaian KP dalam 1 pekan",
        description=(
            "Mahasiswa melengkapi berkas penilaian KP dari instansi/perusahaan "
            "dalam 1 pekan, mengunggahnya ke sistem (Google Drive), dan mencetak "
            "untuk admin jurusan."
        ),
        requirement_type=RequirementType.DOCUMENT,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.MANDATORY,
        evidence_source=_SOP,
        document_id="D021",
        document_title=_TITLE_D021,
        page_number=3,
        original_excerpt=(
            "Melengkapi berkas penilaian KP dari Instansi / Perusahaan Laporan KP "
            "dan berkas 1 pekan berkas lengkap Upload ke sistem (google drive), "
            "print out ke admin jurusan"
        ),
        notes="D001 hlm. 2 menyebut form penilaian instansi '(jika ada)'.",
    ),
)

# Verified procedural context (not mandatory eligibility rules).
KP_SUPPORTING_INFORMATION: tuple[Requirement, ...] = (
    Requirement(
        requirement_id="kp_support_monitoring_every_two_weeks",
        workflow_id="kp",
        title="Frekuensi monitoring dan evaluasi KP",
        description="Monitoring dan evaluasi KP dilaksanakan setiap 2 minggu sekali.",
        requirement_type=RequirementType.PROCEDURE,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.OPTIONAL,
        evidence_source=_SOP,
        document_id="D001",
        document_title=_TITLE_D001,
        page_number=2,
        original_excerpt="Monitoring dan evaluasi dilaksanakan selama 2 minggu sekali.",
    ),
    Requirement(
        requirement_id="kp_support_institution_evaluation_output",
        workflow_id="kp",
        title="Luaran evaluasi dan pengujian di instansi",
        description=(
            "Evaluasi dan pengujian di instansi menghasilkan Sertifikat KP dari "
            "instansi atau surat keterangan telah melaksanakan KP."
        ),
        requirement_type=RequirementType.PROCEDURE,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.OPTIONAL,
        evidence_source=_SOP,
        document_id="D001",
        document_title=_TITLE_D001,
        page_number=2,
        original_excerpt=(
            "Sertifikat KP dari instansi atau surat keterangan telah melaksanakan KP"
        ),
    ),
    Requirement(
        requirement_id="kp_support_seminar_schedule_timeline",
        workflow_id="kp",
        title="Waktu penetapan jadwal ujian seminar",
        description=(
            "Staf Admin Jurusan menentukan jadwal ujian, surat tugas penguji, dan "
            "mengumumkan jadwal ujian paling lama 5 hari kerja."
        ),
        requirement_type=RequirementType.SERVICE,
        verification_status=VerificationStatus.VERIFIED,
        classification=RequirementClassification.OPTIONAL,
        evidence_source=_SP,
        document_id="D034",
        document_title=_TITLE_D034,
        page_number=36,
        original_excerpt=(
            "Staf Admin Jurusan menentukan jadwal ujian, surat tugas penguji dan "
            "mengumumkan jadwal ujian paling lama 5 hari kerja."
        ),
    ),
)

# Candidate rules/gaps that are NOT official KP requirements.
KP_REQUIREMENT_CANDIDATES: tuple[Requirement, ...] = (
    Requirement(
        requirement_id="kp_candidate_minimum_sks",
        workflow_id="kp",
        title="Ambang minimum SKS peserta KP (belum terverifikasi)",
        description=(
            "Tidak ditemukan dokumen KP resmi dalam indeks yang menetapkan jumlah "
            "minimum SKS untuk mengikuti KP."
        ),
        requirement_type=RequirementType.ELIGIBILITY,
        verification_status=VerificationStatus.UNVERIFIED,
        classification=RequirementClassification.CONDITIONAL,
        applicable_conditions=[
            "Hanya berlaku jika dokumen resmi KP/kurikulum prodi menetapkan ambang SKS."
        ],
        notes="Knowledge gap; jangan dianggap syarat resmi.",
    ),
    Requirement(
        requirement_id="kp_candidate_minimum_semester_regular",
        workflow_id="kp",
        title="Ambang minimum semester peserta KP reguler (belum terverifikasi)",
        description=(
            "Tidak ditemukan dokumen resmi dalam indeks yang menetapkan semester "
            "minimum untuk KP reguler."
        ),
        requirement_type=RequirementType.ELIGIBILITY,
        verification_status=VerificationStatus.UNVERIFIED,
        classification=RequirementClassification.CONDITIONAL,
        applicable_conditions=[
            "Hanya berlaku jika dokumen resmi KP/kurikulum prodi menetapkan semester minimum."
        ],
        notes="Knowledge gap; jangan dianggap syarat resmi.",
    ),
    Requirement(
        requirement_id="kp_candidate_minimum_gpa",
        workflow_id="kp",
        title="Ambang minimum IPK peserta KP (belum terverifikasi)",
        description=(
            "Tidak ditemukan dokumen KP resmi dalam indeks yang menetapkan batas "
            "minimum IPK untuk mengikuti KP."
        ),
        requirement_type=RequirementType.ELIGIBILITY,
        verification_status=VerificationStatus.UNVERIFIED,
        classification=RequirementClassification.CONDITIONAL,
        applicable_conditions=[
            "Hanya berlaku jika dokumen resmi KP/kurikulum prodi menetapkan ambang IPK."
        ],
        notes="Knowledge gap; jangan dianggap syarat resmi.",
    ),
    Requirement(
        requirement_id="kp_candidate_prerequisite_courses",
        workflow_id="kp",
        title="Mata kuliah prasyarat KP (belum terverifikasi)",
        description=(
            "Tidak ditemukan dokumen KP resmi dalam indeks yang menetapkan daftar "
            "mata kuliah prasyarat untuk mengikuti KP."
        ),
        requirement_type=RequirementType.ELIGIBILITY,
        verification_status=VerificationStatus.UNVERIFIED,
        classification=RequirementClassification.CONDITIONAL,
        applicable_conditions=[
            "Hanya berlaku jika dokumen resmi KP/kurikulum prodi menetapkan mata kuliah prasyarat."
        ],
        notes="Knowledge gap; jangan dianggap syarat resmi.",
    ),
    Requirement(
        requirement_id="kp_candidate_mbkm_magang_minimum_semester",
        workflow_id="kp",
        title="Semester minimum jalur MBKM Magang/Praktik Kerja (konflik sumber)",
        description=(
            "Pedoman MBKM TI menyebut Magang atau Praktik Kerja dilaksanakan mulai "
            "semester 5, sedangkan SOP Magang dan Penelitian MBKM menyebut mahasiswa "
            "minimal semester 7. Ini mengatur jalur MBKM, bukan KP reguler."
        ),
        requirement_type=RequirementType.ELIGIBILITY,
        verification_status=VerificationStatus.CONFLICTING,
        classification=RequirementClassification.CONDITIONAL,
        applicable_conditions=[
            "Hanya untuk jalur Program MBKM Magang atau Praktik Kerja, bukan KP reguler."
        ],
        evidence_source=_MBKM,
        document_id="D028",
        document_title=_TITLE_D028,
        page_number=24,
        original_excerpt=(
            "Program Magang atau Praktik Kerja dilaksanakan oleh mahasiswa mulai "
            "semester 5 (lima) dengan waktu pelaksanaan maksimal 1 (satu) semester."
        ),
        notes=(
            "Konflik sumber: D023 - SOP Magang dan Penelitian MBKM hlm. 2 menyatakan "
            "'Mahasiswa minimal semester 7'. Tidak diresolusi dengan asumsi."
        ),
    ),
)

KP_REQUIREMENT_CATALOG: tuple[Requirement, ...] = (
    KP_REQUIREMENTS + KP_SUPPORTING_INFORMATION + KP_REQUIREMENT_CANDIDATES
)


def get_kp_requirements() -> list[Requirement]:
    """Return verified official KP requirements only."""
    return list(KP_REQUIREMENTS)


def get_kp_supporting_information() -> list[Requirement]:
    """Return verified supporting procedural information (not mandatory rules)."""
    return list(KP_SUPPORTING_INFORMATION)


def get_kp_requirement_by_id(requirement_id: str) -> Requirement | None:
    """Look up one KP requirement/supporting/candidate record by ID."""
    for item in KP_REQUIREMENT_CATALOG:
        if item.requirement_id == requirement_id:
            return item
    return None


def get_kp_requirements_by_status(
    status: VerificationStatus | str,
) -> list[Requirement]:
    """Return non-supporting KP requirement records matching verification status."""
    target = status if isinstance(status, VerificationStatus) else VerificationStatus(status)
    pool = KP_REQUIREMENTS if target == VerificationStatus.VERIFIED else KP_REQUIREMENT_CANDIDATES
    return [item for item in pool if item.verification_status == target]
