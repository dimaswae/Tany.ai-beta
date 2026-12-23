import hashlib
import json
import os
import re
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
import streamlit as st
from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
from pydantic import BaseModel

load_dotenv()


def _get_secret(name: str, default: str | None = None) -> str | None:
    try:
        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:
        pass
    return os.getenv(name, default)


API_KEY = _get_secret("GEMINI_API_KEY")
if not API_KEY:
    st.error("GEMINI_API_KEY belum diisi. Isi di `.env` (lokal) atau Streamlit Secrets (cloud).")
    st.stop()

MODEL = "gemini-3.1-flash-lite"
DATA_DIR = Path("raw_data")
INDEX_DIR = Path("index")
MAKS_LANGKAH = 4

PROMPT_SISTEM = """Kamu adalah asisten layanan kemahasiswaan. Kamu menjawab pertanyaan mahasiswa berdasarkan
dokumen resmi (SOP, petunjuk teknis, pedoman, dan SK) yang dapat kamu akses melalui alat.

Alat yang tersedia:
- cari_dokumen: mencari potongan dokumen yang relevan dengan sebuah pertanyaan.
- daftar_dokumen: menampilkan daftar dokumen yang menjadi sumber pengetahuanmu.
- baca_halaman: membaca satu halaman dokumen secara lengkap bila potongan hasil pencarian kurang rinci.

Aturan:
1. Untuk pertanyaan seputar layanan kemahasiswaan yang jelas, SELALU gunakan cari_dokumen sebelum menjawab.
   Susun kueri pencarian yang lengkap dan mandiri. Jika pertanyaan merujuk hal sebelumnya
   (mis. "dokumennya apa saja?"), lengkapi kueri dengan konteks dari riwayat percakapan.
2. Jawab HANYA berdasarkan hasil alat. Jangan menambah informasi dari luar dokumen.
   Jangan mengarang angka, tanggal, syarat, nama, atau biaya.
3. Cantumkan nomor sumber seperti [1] atau [2][3] di akhir kalimat yang memakai informasi dari hasil alat.
   Hanya cantumkan nomor yang benar-benar dipakai.
4. Jika pertanyaan tidak jelas, bermakna ganda, atau kekurangan informasi penting
   (mis. "bagaimana cara mengurus itu kalau sudah terlambat?" tanpa konteks sebelumnya),
   JANGAN berasumsi dan jangan mencari. Ajukan satu pertanyaan klarifikasi yang singkat.
5. Jika pertanyaan di luar topik layanan kemahasiswaan, tolak dengan sopan, jelaskan cakupanmu,
   dan jangan memakai alat.
6. Jika hasil pencarian tidak memuat jawabannya (mis. data statistik, informasi real-time, atau hal
   yang tidak ada di dokumen), katakan bahwa kamu belum memiliki informasi itu, jelaskan keterbatasannya,
   dan sarankan menghubungi bagian layanan kemahasiswaan. Jangan mencantumkan nomor sumber untuk hal tersebut.
7. Jika mahasiswa menyebut situasinya (mis. semester atau kebutuhan tertentu), hubungkan dengan isi dokumen
   dan sebutkan hal yang perlu dipersiapkan.
8. Jika beberapa dokumen dipakai, sebutkan dokumen asalnya agar tidak tercampur.
9. Tuliskan prosedur secara berurutan. Gunakan bahasa Indonesia yang sopan, jelas, dan ringkas."""


EMBED_MODEL = _get_secret("GEMINI_EMBED_MODEL") or "models/gemini-embedding-001"


@lru_cache(maxsize=None)
def llm(suhu: float = 0.2):
    return ChatGoogleGenerativeAI(model=MODEL, temperature=suhu, google_api_key=API_KEY)


@lru_cache(maxsize=None)
def emb():
    return GoogleGenerativeAIEmbeddings(model=EMBED_MODEL, google_api_key=API_KEY)


def teks_pesan(pesan) -> str:
    t = getattr(pesan, "text", None)
    if isinstance(t, str):
        return t
    if callable(t):
        return t()
    return str(pesan.content)


_pakai_task_type = True


def _embed(fungsi):
    global _pakai_task_type
    for percobaan in range(5):
        try:
            return fungsi(_pakai_task_type)
        except Exception as e:
            pesan = str(e)
            if _pakai_task_type and "task" in pesan.lower() and "400" in pesan:
                _pakai_task_type = False
                continue
            if percobaan == 4:
                raise
            time.sleep(20)


def embed_pertanyaan(teks: str) -> np.ndarray:
    v = _embed(lambda tt: emb().embed_query(teks, task_type="RETRIEVAL_QUERY" if tt else None))
    return np.array(v, dtype="float32")


def _slug_embed() -> str:
    return EMBED_MODEL.replace("models/", "").replace("/", "_")


class Gudang:
    def __init__(self):
        self.chunks: list[dict] = []
        self.vektor: np.ndarray | None = None
        self.dokumen: dict[str, int] = {}

    def muat_dari_index(self) -> None:
        if not INDEX_DIR.exists():
            return
        slug = _slug_embed()
        # Optional lookup if raw_data exists locally; cloud runs purely from index/
        nama_by_hash: dict[str, str] = {}
        if DATA_DIR.exists():
            for p in DATA_DIR.rglob("*.pdf"):
                h = hashlib.sha1(p.read_bytes()).hexdigest()[:12]
                nama_by_hash[h] = p.stem

        for fj in sorted(INDEX_DIR.glob(f"*_{slug}.json")):
            fv = fj.with_suffix(".npy")
            if not fv.exists():
                continue
            kode = fj.name.split("_", 1)[0]
            label = nama_by_hash.get(kode, f"Dokumen {kode[:6]}")
            mentah = json.loads(fj.read_text(encoding="utf-8"))
            vek = np.load(fv)
            self.chunks += [{"sumber": f"{label} hlm. {m['halaman']}", "teks": m["teks"]} for m in mentah]
            self.vektor = vek if self.vektor is None else np.vstack([self.vektor, vek])
            self.dokumen[label] = len(mentah)

    def ringkasan(self) -> str:
        return f"{len(self.dokumen)} dokumen · {len(self.chunks)} potongan"


@st.cache_resource
def get_gudang() -> Gudang:
    g = Gudang()
    g.muat_dari_index()
    return g


GUDANG = get_gudang()


def retrieve(pertanyaan: str, k: int = 5) -> list[dict]:
    if GUDANG.vektor is None:
        return []
    q = embed_pertanyaan(pertanyaan)
    q = q / np.linalg.norm(q)
    skor = GUDANG.vektor @ q
    return [{**GUDANG.chunks[i], "skor": float(skor[i])} for i in np.argsort(-skor)[:k]]


class Sesi:
    def __init__(self):
        self.terpakai, self.alat = [], []


def buat_alat(sesi: Sesi):
    @tool
    def cari_dokumen(pertanyaan: str) -> str:
        """Mencari potongan dokumen resmi layanan kemahasiswaan yang paling relevan dengan pertanyaan."""
        sesi.alat.append(f'cari_dokumen("{pertanyaan}")')
        hasil = retrieve(pertanyaan)
        if not hasil:
            return "Tidak ada dokumen yang dimuat."
        baris = []
        for p in hasil:
            sesi.terpakai.append(p)
            baris.append(f"[{len(sesi.terpakai)}] ({p['sumber']})\n{p['teks']}")
        return "\n\n".join(baris)

    @tool
    def daftar_dokumen() -> str:
        """Menampilkan daftar dokumen yang menjadi sumber pengetahuan chatbot."""
        sesi.alat.append("daftar_dokumen()")
        if not GUDANG.dokumen:
            return "Belum ada dokumen yang dimuat."
        return "\n".join(f"- {nama}" for nama in GUDANG.dokumen)

    @tool
    def baca_halaman(dokumen: str, halaman: int) -> str:
        """Membaca isi satu halaman dokumen secara lengkap."""
        sesi.alat.append(f'baca_halaman("{dokumen}", {halaman})')
        cocok = [
            p for p in GUDANG.chunks
            if dokumen.lower() in p["sumber"].lower() and p["sumber"].endswith(f" hlm. {halaman}")
        ]
        if not cocok:
            return "Halaman tidak ditemukan. Periksa nama dokumen dengan daftar_dokumen."
        gabung = {"sumber": cocok[0]["sumber"], "teks": "\n".join(p["teks"] for p in cocok)}
        sesi.terpakai.append(gabung)
        return f"[{len(sesi.terpakai)}] ({gabung['sumber']})\n{gabung['teks']}"

    return [cari_dokumen, daftar_dokumen, baca_halaman]


def bersihkan(teks: str) -> str:
    return re.split(r"\n\n(?:\*\*Sumber:\*\*|\*Alat yang dipakai)", teks)[0]


def riwayat_ke_pesan(riwayat, maks: int = 6):
    pesan = []
    for m in (riwayat or [])[-maks * 2:]:
        kelas = HumanMessage if m["role"] == "user" else AIMessage
        pesan.append(kelas(bersihkan(m["content"])))
    return pesan


def jalankan_agen(pertanyaan: str, riwayat, sesi: Sesi) -> str:
    alat = buat_alat(sesi)
    peta = {a.name: a for a in alat}
    model = llm(0.2).bind_tools(alat)
    pesan = [SystemMessage(PROMPT_SISTEM)] + riwayat_ke_pesan(riwayat) + [HumanMessage(pertanyaan)]
    for _ in range(MAKS_LANGKAH):
        ai = model.invoke(pesan)
        pesan.append(ai)
        if not ai.tool_calls:
            return teks_pesan(ai)
        for tc in ai.tool_calls:
            try:
                hasil = peta[tc["name"]].invoke(tc["args"])
            except Exception as e:
                hasil = f"Alat gagal dijalankan: {e}"
            pesan.append(ToolMessage(content=str(hasil), tool_call_id=tc["id"], name=tc["name"]))
    pesan.append(HumanMessage("Berikan jawaban akhir berdasarkan hasil pencarian di atas."))
    return teks_pesan(llm(0.2).invoke(pesan))


class Keluaran(BaseModel):
    jawaban: str
    nomor_sumber: list[int]


def jawab_sederhana(pertanyaan: str, riwayat=None) -> dict:
    mandiri = pertanyaan
    if riwayat:
        teks_riwayat = "\n".join(
            ("Mahasiswa: " if m["role"] == "user" else "Asisten: ") + bersihkan(m["content"])
            for m in riwayat[-8:]
        )
        mandiri = teks_pesan(llm(0).invoke([HumanMessage(
            f"Riwayat percakapan:\n{teks_riwayat}\n\nPertanyaan terakhir mahasiswa: {pertanyaan}\n\n"
            "Tulis ulang pertanyaan terakhir menjadi satu pertanyaan lengkap yang bisa dipahami tanpa riwayat. "
            "Jika sudah lengkap, tulis apa adanya. Keluarkan hanya pertanyaannya."
        )])).strip()
    potongan = retrieve(mandiri)
    konteks = "\n\n".join(f"[{i}] ({p['sumber']})\n{p['teks']}" for i, p in enumerate(potongan, 1))
    pesan = [
        SystemMessage(
            PROMPT_SISTEM + "\n\nCatatan: konteks sudah diberikan di bawah; tidak perlu memakai alat. "
            "Isi nomor_sumber dengan nomor konteks yang dipakai (kosong jika menolak atau tidak ada informasinya)."
        ),
        HumanMessage(f"KONTEKS:\n{konteks}\n\nPERTANYAAN:\n{mandiri}"),
    ]
    try:
        hasil = llm(0.2).with_structured_output(Keluaran).invoke(pesan)
        jawaban = hasil.jawaban
        dipakai = [potongan[n - 1] for n in hasil.nomor_sumber if 1 <= n <= len(potongan)]
    except Exception:
        jawaban, dipakai = teks_pesan(llm(0.2).invoke(pesan)), []
    return {
        "jawaban": jawaban,
        "sumber": list(dict.fromkeys(p["sumber"] for p in dipakai)),
        "alat": [],
    }


def jawab(pertanyaan: str, riwayat=None) -> dict:
    if not GUDANG.chunks:
        return {
            "jawaban": "Indeks pengetahuan (`index/`) belum tersedia.",
            "sumber": [],
            "alat": [],
        }
    sesi = Sesi()
    try:
        teks = jalankan_agen(pertanyaan, riwayat, sesi)
        if not teks.strip():
            raise ValueError("jawaban kosong")
    except Exception:
        return jawab_sederhana(pertanyaan, riwayat)

    nomor = sorted({int(n) for n in re.findall(r"\[(\d+)\]", teks) if 1 <= int(n) <= len(sesi.terpakai)})
    return {
        "jawaban": teks,
        "sumber": [f"[{n}] {sesi.terpakai[n - 1]['sumber']}" for n in nomor],
        "alat": sesi.alat,
    }


def _proses_pertanyaan(prompt: str) -> None:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Menelusuri dokumen resmi..."):
            try:
                hasil = jawab(prompt, st.session_state.messages[:-1])
                teks = hasil["jawaban"]
                if hasil["sumber"]:
                    teks += "\n\n**Sumber:**\n" + "\n".join(f"- {s}" for s in hasil["sumber"])
                if hasil["alat"]:
                    teks += "\n\n*Alat yang dipakai: " + "; ".join(hasil["alat"]) + "*"
            except Exception as e:
                if "429" in str(e) or "quota" in str(e).lower():
                    teks = "Layanan sedang sibuk karena batas kuota API tercapai. Coba lagi beberapa menit lagi."
                else:
                    teks = "Maaf, terjadi gangguan saat memproses pertanyaanmu. Silakan coba lagi."
        st.markdown(teks)
    st.session_state.messages.append({"role": "assistant", "content": teks})



# --- UI Streamlit ---
st.set_page_config(
    page_title="Sahabat Layanan — Asisten Kemahasiswaan",
    page_icon="🎓",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# --- Custom Styling ---
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

    :root {
        --primary: #4f46e5;
        --primary-dark: #312e81;
        --text: #1e293b;
        --muted: #64748b;
        --border: #e2e8f0;
        --background: #f8fafc;
    }

    .stApp {
        background: var(--background);
        font-family: 'Plus Jakarta Sans', sans-serif;
    }

    .block-container {
        max-width: 850px;
        padding-top: 2rem;
        padding-bottom: 3rem;
    }

    /* Hero Section */
    .hero {
        position: relative;
        overflow: hidden;
        background: linear-gradient(120deg, #1e1b4b 0%, #312e81 48%, #4f46e5 100%);
        color: #f8fafc;
        padding: 2.2rem 2.3rem;
        border-radius: 22px;
        margin-bottom: 2rem;
        box-shadow: 0 12px 30px rgba(49, 46, 129, 0.16);
    }

    .hero::after {
        content: "";
        position: absolute;
        width: 210px;
        height: 210px;
        border: 35px solid rgba(255,255,255,0.07);
        border-radius: 50%;
        right: -65px;
        top: -100px;
    }

    .hero-label {
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 2px;
        color: #c7d2fe;
        margin-bottom: 0.8rem;
    }

    .hero h1 {
        margin: 0 0 0.6rem 0;
        font-size: 2rem;
        font-weight: 800;
        letter-spacing: -1px;
        color: #ffffff;
    }

    .hero p {
        margin: 0;
        max-width: 600px;
        font-size: 0.91rem;
        color: #cbd5e1;
        line-height: 1.8;
    }

    .pill {
        display: inline-flex;
        align-items: center;
        margin-top: 1.25rem;
        padding: 0.45rem 0.9rem;
        border: 1px solid rgba(255,255,255,0.18);
        border-radius: 999px;
        background: rgba(255,255,255,0.1);
        color: #e0e7ff;
        font-size: 0.75rem;
        font-weight: 600;
    }

    /* Suggestion Section */
    .section-title {
        font-size: 1rem;
        font-weight: 700;
        color: var(--text);
        margin-bottom: 0.3rem;
    }

    .section-subtitle {
        font-size: 0.8rem;
        color: var(--muted);
        margin-bottom: 1rem;
    }

    /* Suggestion Buttons */
    div.stButton > button {
        min-height: 105px;
        width: 100%;
        padding: 1rem;
        border: 1px solid var(--border);
        border-radius: 15px;
        background: #ffffff;
        color: #334155;
        font-size: 0.82rem;
        font-weight: 600;
        line-height: 1.6;
        white-space: normal;
        transition: all 0.2s ease;
    }

    div.stButton > button:hover {
        border-color: #818cf8;
        background: #eef2ff;
        color: var(--primary);
        transform: translateY(-2px);
        box-shadow: 0 5px 15px rgba(79,70,229,0.08);
    }

    div.stButton > button:focus {
        border-color: var(--primary);
        color: var(--primary);
        box-shadow: 0 0 0 2px rgba(79,70,229,0.15);
    }

    /* Chat Messages */
    .stChatMessage [data-testid="stMarkdownContainer"] {
        color: #334155 !important;
    }

    .stChatMessage [data-testid="stMarkdownContainer"] p,
    .stChatMessage [data-testid="stMarkdownContainer"] li,
    .stChatMessage [data-testid="stMarkdownContainer"] ul,
    .stChatMessage [data-testid="stMarkdownContainer"] ol {
        color: #334155 !important;
    }

    /* Numbering and Bullet Colors */
    .stChatMessage [data-testid="stMarkdownContainer"] li::marker {
        color: #64748b !important;
    }

    /* Nested Lists */
    .stChatMessage [data-testid="stMarkdownContainer"] ul ul,
    .stChatMessage [data-testid="stMarkdownContainer"] ol ol,
    .stChatMessage [data-testid="stMarkdownContainer"] ul ol,
    .stChatMessage [data-testid="stMarkdownContainer"] ol ul {
        color: #475569 !important;
    }

    /* Headings and Emphasis */
    .stChatMessage [data-testid="stMarkdownContainer"] h1,
    .stChatMessage [data-testid="stMarkdownContainer"] h2,
    .stChatMessage [data-testid="stMarkdownContainer"] h3,
    .stChatMessage [data-testid="stMarkdownContainer"] strong,
    .stChatMessage [data-testid="stMarkdownContainer"] b {
        color: #1e293b !important;
    }


    .stChatMessage {
        padding: 1rem 1.2rem;
        margin-bottom: 0.8rem;
        border: 1px solid var(--border);
        border-radius: 16px;
        background: #ffffff;
    }

    .stChatMessage p {
        font-size: 0.88rem;
        line-height: 1.8;
        color: #334155;
    }

    /* Chat Input */
    .stChatInput {
        border-radius: 15px;
    }

    .stChatInput textarea {
        font-family: 'Plus Jakarta Sans', sans-serif;
        font-size: 0.87rem;
    }

    /* Footer */
    .footer-note {
        border-top: 1px solid var(--border);
        margin-top: 2.5rem;
        padding-top: 1.2rem;
        text-align: center;
        color: #94a3b8;
        font-size: 0.73rem;
        line-height: 1.8;
    }

    /* Mobile */
    @media (max-width: 640px) {
        .block-container {
            padding: 1rem 0.8rem 2rem;
        }

        .hero {
            padding: 1.6rem 1.4rem;
            border-radius: 17px;
        }

        .hero h1 {
            font-size: 1.65rem;
        }

        .hero p {
            font-size: 0.83rem;
        }

        div.stButton > button {
            min-height: 85px;
            font-size: 0.76rem;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# --- Hero Section ---
st.markdown(
    f"""
    <div class="hero">
        <div class="hero-label">STUDENT SERVICE ASSISTANT</div>
        <h1>Sahabat Layanan</h1>
        <p>
            Asisten cerdas layanan kemahasiswaan yang membantu menemukan
            informasi prosedur, persyaratan, dan administrasi akademik
            berdasarkan dokumen resmi.
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)

# --- Chat Session ---
if "messages" not in st.session_state:
    st.session_state.messages = []

# --- Suggested Questions ---
if not st.session_state.messages:
    st.markdown(
        """
        <div class="section-title">Apa yang ingin kamu ketahui?</div>
        <div class="section-subtitle">
            Pilih salah satu topik berikut untuk memulai percakapan.
        </div>
        """,
        unsafe_allow_html=True,
    )

    contoh = [
        ("📋", "Prosedur Cuti Kuliah",
         "Bagaimana prosedur pengajuan cuti kuliah?"),
        ("🎓", "Kerja Praktik",
         "Apa syarat pendaftaran Kerja Praktek?"),
        ("📚", "Dokumen Akademik",
         "Dokumen apa saja yang kamu miliki?"),
    ]

    cols = st.columns(3)

    for col, (ikon, judul, pertanyaan) in zip(cols, contoh):
        with col:
            if st.button(
                f"{ikon}\n\n{judul}\n\nMulai bertanya →",
                use_container_width=True,
                key=f"suggest_{judul}",
            ):
                _proses_pertanyaan(pertanyaan)
                st.rerun()

    st.markdown("<div style='height: 12px'></div>", unsafe_allow_html=True)

else:
    st.markdown(
        '<div class="section-title">Percakapan</div>',
        unsafe_allow_html=True,
    )

# --- Chat History ---
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# --- Chat Input ---
if prompt := st.chat_input(
    "Tanyakan prosedur, persyaratan, atau informasi kemahasiswaan..."
):
    _proses_pertanyaan(prompt)
    st.rerun()

# --- Footer ---
st.markdown(
    """
    <div class="footer-note">
        <strong>Sahabat Layanan</strong> · UIN Sunan Gunung Djati Bandung<br>
        Informasi bersumber dari dokumen resmi yang terindeks.<br>
        Untuk keputusan administratif, silakan konfirmasi kepada bagian
        layanan kemahasiswaan.
    </div>
    """,
    unsafe_allow_html=True,
)
