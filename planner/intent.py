"""Conservative deterministic intent helpers for KP planner routing."""

from __future__ import annotations

_ACTIVATION_PHRASES = (
    "persiapan kp",
    "mempersiapkan kp",
    "rencanakan kp",
    "perencanaan kp",
    "siapkan kp",
    "persiapkan kerja praktek",
    "mempersiapkan kerja praktek",
    "persiapan kerja praktek",
    "persiapkan kerja praktik",
    "mempersiapkan kerja praktik",
    "persiapan kerja praktik",
)

_RESUME_PHRASES = (
    "lanjutkan persiapan kp",
    "lanjut persiapan kp",
    "lanjutkan kp",
    "lanjut kp",
    "resume kp",
    "lanjutkan persiapan kerja praktek",
    "lanjut persiapan kerja praktek",
    "lanjutkan persiapan kerja praktik",
    "lanjut persiapan kerja praktik",
    "lanjutkan pengumpulan data kp",
    "kembali ke persiapan kp",
    "teruskan persiapan kp",
)

_CANCEL_PHRASES = (
    "batalkan persiapan kp",
    "batalkan kp",
    "batal persiapan kp",
    "batal kp",
    "cancel kp",
    "batalkan persiapan kerja praktek",
    "batalkan kerja praktek",
    "batalkan persiapan kerja praktik",
    "batalkan kerja praktik",
    "hentikan persiapan kp",
    "hentikan kp",
    "berhenti persiapan kp",
)

_NEGATIONS = ("jangan", "tidak usah", "belum perlu", "do not", "don't")

_QUESTION_STARTERS = (
    "apa ",
    "apakah ",
    "bagaimana ",
    "berapa ",
    "kapan ",
    "mengapa ",
    "kenapa ",
    "siapa ",
    "di mana ",
    "ke mana ",
    "dari mana ",
    "adakah ",
    "bisakah ",
    "bolehkah ",
)
_QUESTION_WORDS = {"apa", "apakah", "bagaimana", "berapa", "kapan", "mengapa", "kenapa", "siapa"}


def _norm(text: str) -> str:
    return " ".join((text or "").lower().split())


def _negated(norm: str) -> bool:
    return any(neg in norm for neg in _NEGATIONS)


def _starts_question(norm: str) -> bool:
    return norm in _QUESTION_WORDS or norm.startswith(_QUESTION_STARTERS)


def looks_like_question(text: str) -> bool:
    """Return True when a message looks like an information question."""
    norm = _norm(text)
    return "?" in (text or "") or _starts_question(norm)


def is_kp_planner_cancel(user_message: str) -> bool:
    """Explicit cancellation command; negated or interrogative phrasing is ignored."""
    norm = _norm(user_message)
    if not norm or _negated(norm) or _starts_question(norm):
        return False
    return any(phrase in norm for phrase in _CANCEL_PHRASES)


def is_kp_planner_resume(user_message: str) -> bool:
    """Explicit resume command; negated or interrogative phrasing is ignored."""
    norm = _norm(user_message)
    if not norm or _negated(norm) or _starts_question(norm):
        return False
    if any(phrase in norm for phrase in _CANCEL_PHRASES):
        return False
    return any(phrase in norm for phrase in _RESUME_PHRASES)


def is_kp_planner_activation(user_message: str) -> bool:
    """Return True only for explicit, non-question KP planning requests."""
    norm = _norm(user_message)
    if not norm or _negated(norm) or _starts_question(norm):
        return False
    if is_kp_planner_cancel(user_message) or is_kp_planner_resume(user_message):
        return False
    return any(phrase in norm for phrase in _ACTIVATION_PHRASES)
