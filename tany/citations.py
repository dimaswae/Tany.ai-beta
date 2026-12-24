"""Citation extraction, source identity, deduplication, and reconciliation."""

from __future__ import annotations

import re

_SOURCE_RE = re.compile(r"^(?:\[(\d+)\]\s*)?(.+?)\s+hlm\.\s+(\d+)$")
_FOOTER_RE = re.compile(
    r"\n\n\*\*Sumber:\*\*\s*\n(.*?)(?=\n\n\*Alat yang dipakai:|\Z)", re.S
)
_CITATION_RE = re.compile(r"\[\s*(-?\d+)\s*\]")


def extract_citation_numbers(teks: str, jumlah_sumber: int) -> list[int]:
    if not isinstance(teks, str):
        return []
    return sorted(
        {
            int(n)
            for n in re.findall(r"\[(\d+)\]", teks)
            if 1 <= int(n) <= jumlah_sumber
        }
    )


def map_agent_sources(nomor: list[int], terpakai: list[dict]) -> list[str]:
    return [f"[{n}] {terpakai[n - 1]['sumber']}" for n in nomor]


def map_structured_chunks(nomor_sumber, potongan: list[dict]) -> list[dict]:
    hasil = []
    for n in nomor_sumber or []:
        if isinstance(n, bool) or not isinstance(n, int):
            continue
        if 1 <= n <= len(potongan):
            hasil.append(potongan[n - 1])
    return hasil


def _parse_sumber(teks):
    if not isinstance(teks, str):
        return None
    m = _SOURCE_RE.match(teks.strip())
    if not m:
        return None
    nomor = int(m.group(1)) if m.group(1) else None
    return nomor, m.group(2).strip(), int(m.group(3))


def _title_identity(title: str) -> str:
    normalized = title.strip().casefold()
    m = re.match(r"^([a-z]+\d+)(?:\s*-\s*.*)?$", normalized)
    if m:
        return f"id:{m.group(1)}"
    return f"title:{normalized}"


def source_identity(source: dict | str):
    """Stable identity: doc_id + page when available, else title + page."""
    if isinstance(source, str):
        parsed = _parse_sumber(source)
        if parsed:
            _, title, page = parsed
            return (_title_identity(title), page)
        return ("text", source.strip().casefold())
    if not isinstance(source, dict):
        return ("text", str(source).strip().casefold())
    doc_id = source.get("doc_id")
    page = source.get("halaman")
    if doc_id is not None and page is not None and not isinstance(page, bool):
        try:
            page = int(page)
        except (TypeError, ValueError):
            pass
        return (f"id:{str(doc_id).strip().casefold()}", page)
    parsed = _parse_sumber(source.get("sumber", ""))
    if parsed:
        _, title, parsed_page = parsed
        return (_title_identity(title), parsed_page)
    return ("text", str(source.get("sumber", "")).strip().casefold())


def _validated_historical_source(raw: str, gudang):
    parsed = _parse_sumber(raw)
    if parsed is None:
        return None
    _, title, page = parsed
    if gudang is None or not hasattr(gudang, "baca_halaman"):
        return None
    try:
        page_data = gudang.baca_halaman(title, page)
    except Exception:
        page_data = None
    if not isinstance(page_data, dict) or not page_data:
        return None
    sumber = str(page_data.get("sumber") or f"{title} hlm. {page}")
    halaman = page_data.get("halaman", page)
    doc_id = page_data.get("doc_id")
    ident_source = (
        {"doc_id": doc_id, "halaman": halaman, "sumber": sumber}
        if doc_id is not None
        else {"sumber": sumber}
    )
    return {
        "sumber": sumber,
        "identity": source_identity(ident_source),
    }


def _history_citation_maps(riwayat, gudang) -> list[dict]:
    """Extract validated, numbered sources from prior assistant messages."""
    hasil = []
    for idx, msg in enumerate(riwayat or []):
        if not isinstance(msg, dict) or msg.get("role") != "assistant":
            continue
        entries = []
        sumber_list = msg.get("sumber")
        if isinstance(sumber_list, list) and sumber_list:
            for pos, raw in enumerate(sumber_list, start=1):
                if not isinstance(raw, str):
                    continue
                parsed = _parse_sumber(raw)
                number = parsed[0] if parsed and parsed[0] is not None else pos
                entries.append((number, raw))
        else:
            content = msg.get("content")
            if isinstance(content, str):
                m = _FOOTER_RE.search(content)
                if m:
                    next_num = 1
                    for line in m.group(1).splitlines():
                        line = line.strip()
                        if not line.startswith("- "):
                            continue
                        raw = line[2:].strip()
                        if not raw:
                            continue
                        parsed = _parse_sumber(raw)
                        number = (
                            parsed[0]
                            if parsed and parsed[0] is not None
                            else next_num
                        )
                        entries.append((number, raw))
                        next_num = max(next_num, number) + 1
        if not entries:
            continue
        validated = {}
        for number, raw in entries:
            src = _validated_historical_source(raw, gudang)
            if src is not None:
                validated[number] = src
        hasil.append({"turn": idx, "sources": validated})
    return hasil


def reconcile_agent_citations(
    teks: str,
    terpakai: list[dict],
    *,
    riwayat=None,
    gudang=None,
) -> tuple[str, list[str], list[dict]]:
    """Validate, deduplicate, and renumber citation markers and sources."""
    if not isinstance(teks, str):
        teks = ""

    current = {}
    for idx, p in enumerate(terpakai or [], start=1):
        if not isinstance(p, dict) or not p.get("sumber"):
            continue
        current[idx] = {
            "sumber": str(p["sumber"]),
            "identity": source_identity(p),
            "origin": "current",
        }
    history_maps = _history_citation_maps(riwayat, gudang)

    def lookup(n: int):
        if n in current:
            return current[n]
        for hm in reversed(history_maps):
            if n in hm["sources"]:
                src = hm["sources"][n]
                return {
                    "sumber": src["sumber"],
                    "identity": src["identity"],
                    "origin": f"history_turn_{hm['turn']}",
                }
        return None

    used: dict = {}
    final_entries: list[dict] = []
    provenance: list[dict] = []
    removed = False

    def replace(match):
        nonlocal removed
        n = int(match.group(1))
        src = lookup(n)
        if src is None:
            removed = True
            return ""
        ident = src["identity"]
        if ident not in used:
            new_n = len(final_entries) + 1
            used[ident] = new_n
            final_entries.append(src)
            provenance.append(
                {
                    "number": new_n,
                    "sumber": src["sumber"],
                    "origin": src["origin"],
                    "identity": list(ident),
                }
            )
        return f"[{used[ident]}]"

    new_teks = _CITATION_RE.sub(replace, teks)
    if removed:
        new_teks = re.sub(r"[ \t]{2,}", " ", new_teks)
        new_teks = re.sub(r"[ \t]+([.,;:!?])", r"\1", new_teks)
    citations = [
        f"[{i}] {entry['sumber']}" for i, entry in enumerate(final_entries, 1)
    ]
    return new_teks, citations, provenance
