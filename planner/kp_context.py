"""Candidate KP (Kerja Praktik) context schema isolated from generic gathering logic.

Note: All fields below are candidate context fields, NOT verified official KP requirements.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from planner.gathering import FieldSpec, GatheringResult, gather_information


def _validate_semester(value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError("Semester harus berupa angka bulat 1-16.")
    sem = int(value)
    if not 1 <= sem <= 16:
        raise ValueError("Semester harus di antara 1 sampai 16.")
    return sem


def _validate_sks(value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError("SKS harus berupa angka bulat 0-200.")
    sks = int(value)
    if not 0 <= sks <= 200:
        raise ValueError("SKS harus di antara 0 sampai 200.")
    return sks


def _validate_gpa(value: Any) -> float:
    if isinstance(value, bool):
        raise ValueError("IPK harus berupa angka 0.0-4.0.")
    gpa = float(value)
    if not 0.0 <= gpa <= 4.0:
        raise ValueError("IPK harus di antara 0.0 sampai 4.0.")
    return round(gpa, 2)


def _validate_date(value: Any) -> str:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        return date.fromisoformat(value.strip()).isoformat()
    raise ValueError("Tanggal harus berformat YYYY-MM-DD.")


def _validate_courses(value: Any) -> list[str]:
    if isinstance(value, str):
        items = [p.strip() for p in value.split(",") if p.strip()]
    elif isinstance(value, (list, tuple)):
        items = [str(p).strip() for p in value if str(p).strip()]
    else:
        raise ValueError("Daftar mata kuliah prasyarat tidak valid.")
    if not items:
        raise ValueError("Daftar mata kuliah prasyarat kosong.")
    return items


KP_FIELD_SPECS: list[FieldSpec] = [
    FieldSpec(
        name="program_study",
        description="Program studi mahasiswa.",
        question="Apa program studi kamu saat ini?",
        required=True,
        verified_requirement=False,
    ),
    FieldSpec(
        name="current_semester",
        description="Semester aktif mahasiswa (1-16).",
        question="Kamu saat ini berada di semester berapa?",
        required=True,
        verified_requirement=False,
        validator=_validate_semester,
    ),
    FieldSpec(
        name="completed_sks",
        description="Jumlah SKS yang sudah ditempuh.",
        question="Berapa jumlah SKS yang sudah kamu tempuh?",
        required=True,
        verified_requirement=False,
        validator=_validate_sks,
    ),
    FieldSpec(
        name="gpa",
        description="Indeks Prestasi Kumulatif (opsional kecuali diwajibkan dokumen resmi).",
        question="Berapa IPK kamu saat ini? (opsional)",
        required=False,
        verified_requirement=False,
        validator=_validate_gpa,
    ),
    FieldSpec(
        name="prerequisite_courses",
        description="Mata kuliah prasyarat yang sudah diambil (opsional).",
        question="Mata kuliah prasyarat apa saja yang sudah kamu ambil? (opsional)",
        required=False,
        verified_requirement=False,
        validator=_validate_courses,
    ),
    FieldSpec(
        name="target_start_date",
        description="Perkiraan tanggal mulai KP (YYYY-MM-DD).",
        question="Kapan rencana tanggal mulai KP kamu? (format YYYY-MM-DD, opsional)",
        required=False,
        verified_requirement=False,
        validator=_validate_date,
    ),
    FieldSpec(
        name="target_duration",
        description="Perkiraan durasi KP (opsional).",
        question="Berapa lama rencana durasi KP kamu? (opsional)",
        required=False,
        verified_requirement=False,
    ),
    FieldSpec(
        name="internship_location",
        description="Lokasi/kota rencana KP (opsional).",
        question="Di kota atau lokasi mana kamu berencana melaksanakan KP? (opsional)",
        required=False,
        verified_requirement=False,
    ),
    FieldSpec(
        name="prospective_company",
        description="Calon instansi/perusahaan tempat KP (opsional).",
        question="Apakah sudah ada calon instansi/perusahaan tujuan KP? (opsional)",
        required=False,
        verified_requirement=False,
    ),
]


def gather_kp_context(
    goal: str,
    *,
    new_answers: dict[str, Any] | None = None,
    existing_context: dict[str, Any] | None = None,
) -> GatheringResult:
    """Gather candidate KP student context across one or more turns."""
    return gather_information(
        goal,
        KP_FIELD_SPECS,
        new_answers=new_answers,
        existing_context=existing_context,
    )
