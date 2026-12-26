import calendar
import html
from datetime import date

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Figtree:wght@400;500;600;700&display=swap');

html, body, .stApp, .stMarkdown, button, textarea, h1, h2, h3 { font-family: 'Figtree', sans-serif !important; }
.block-container { max-width: 1200px; padding-top: 3.5rem; }

[data-testid="stSidebar"] { background: #DCE8F1; border-right: 1px solid #C5D6E4; }
[data-testid="stSidebar"] .stButton > button { justify-content: flex-start; background: transparent; border: 0; color: #232B38; }
[data-testid="stSidebar"] .stButton > button:hover { background: #C9DCEA; }
[data-testid="stSidebar"] .stButton > button[kind="primary"] { background: #2F3A4C; color: #FFFFFF; font-weight: 600; }

.stButton > button, .stDownloadButton > button { border-radius: 12px; min-height: 44px; }
[data-testid="stMain"] .stButton > button[kind="secondary"]:hover { border-color: #2F3A4C; background: #EDF3F8; color: #232B38; }
button:focus-visible { outline: 3px solid #5B8DB8; outline-offset: 2px; }

.sapaan h2 { margin: 0; padding: 0; font-size: 1.9rem; letter-spacing: -.01em; }
.sapaan p { color: #5B6575; margin: 4px 0 20px; }

[data-testid="stChatMessage"] { background: #FFFFFF; border: 1px solid #D5DEE8; border-radius: 16px; padding: 14px 16px; }
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) { background: #E3EDF5; border-color: #C5D6E4; }

.kalender { border: 1px solid #D5DEE8; border-radius: 16px; padding: 14px; background: #FFFFFF; margin-bottom: 12px; }
.kalender table { width: 100%; border-collapse: collapse; text-align: center; font-size: .85rem; margin-top: 8px; }
.kalender th, .kalender td { border: 0; padding: 3px 0; }
.kalender th { color: #5B6575; font-weight: 500; }
.kalender span { display: inline-block; width: 28px; line-height: 28px; border-radius: 50%; }
.kalender .hari-ini { background: #2F3A4C; color: #FFFFFF; }
.kalender .tenggat { background: #B3CDE0; font-weight: 700; }
.kalender small { color: #5B6575; }

.ringkasan { display: flex; align-items: center; justify-content: space-between; gap: 12px;
    background: #2F3A4C; color: #FFFFFF; border-radius: 16px; padding: 14px 18px; margin-bottom: 10px; }
.ringkasan small { display: block; color: #D5DEE8; }
.cincin { flex: none; width: 56px; height: 56px; border-radius: 50%; display: grid; place-items: center; }
.cincin span { width: 44px; height: 44px; border-radius: 50%; display: grid; place-items: center;
    background: #FFFFFF; color: #232B38; font-size: .8rem; font-weight: 700; }

[class*="st-key-kolom_"] { background: #E9EEF3; border-radius: 16px; padding: 12px; }
[class*="st-key-kartu_"] { background: #FFFFFF; border: 1px solid #D5DEE8 !important; border-radius: 14px; }
[class*="st-key-kartu_proses"] { border-left: 6px solid #5B8DB8 !important; }
[class*="st-key-kartu_selesai"] { border-left: 6px solid #3F8F6B !important; }
</style>
"""


def sapaan(judul: str, keterangan: str) -> str:
    return f'<div class="sapaan"><h2>{html.escape(judul)}</h2><p>{html.escape(keterangan)}</p></div>'


def ringkasan_progres(judul: str, keterangan: str, persen: int) -> str:
    return (
        f'<div class="ringkasan"><div><b>{html.escape(judul)}</b><small>{html.escape(keterangan)}</small></div>'
        f'<div class="cincin" style="background:conic-gradient(#B3CDE0 {persen}%, #5B6575 0)">'
        f"<span>{persen}%</span></div></div>"
    )


def kalender_bulan(hari_ini: date, daftar_tenggat: set[str]) -> str:
    baris = "<tr>" + "".join(f"<th>{hari}</th>" for hari in ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]) + "</tr>"
    for minggu in calendar.monthcalendar(hari_ini.year, hari_ini.month):
        baris += "<tr>"
        for nomor_hari in minggu:
            if nomor_hari == 0:
                baris += "<td></td>"
                continue
            tanggal = date(hari_ini.year, hari_ini.month, nomor_hari)
            kelas = "hari-ini" if tanggal == hari_ini else "tenggat" if tanggal.isoformat() in daftar_tenggat else ""
            baris += f'<td><span class="{kelas}">{nomor_hari}</span></td>'
        baris += "</tr>"
    bulan = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September",
             "Oktober", "November", "Desember"][hari_ini.month - 1]
    return (f'<div class="kalender"><b>{bulan} {hari_ini.year}</b><table>{baris}</table>'
            '<small>Gelap: hari ini. Biru: tenggat.</small></div>')
