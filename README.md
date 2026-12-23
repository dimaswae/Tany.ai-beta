<div align="center">

<h1>🎓 Sahabat Layanan</h1>
<p><strong>Asisten AI Layanan Kemahasiswaan berbasis RAG &amp; Function Calling</strong></p>
<p>Menjawab pertanyaan mahasiswa seputar SOP, petunjuk teknis, pedoman akademik, dan SK secara akurat dengan sitasi sumber resmi.</p>

<p>
  <img src="https://img.shields.io/badge/Streamlit-FF4B4B?style=flat-square&logo=streamlit&logoColor=white" alt="Streamlit" />
  <img src="https://img.shields.io/badge/Gemini-3.1%20Flash--Lite-1E3A8A?style=flat-square&logo=googlegemini&logoColor=white" alt="Gemini" />
  <img src="https://img.shields.io/badge/LangChain-1.4.9-0F172A?style=flat-square" alt="LangChain" />
  <img src="https://img.shields.io/badge/Knowledge%20Base-34%20Dokumen%20PDF-059669?style=flat-square" alt="Knowledge Base" />
</p>

</div>

---

## Ringkasan

**Sahabat Layanan** adalah proyek UAS *AI Chatbot* (Sains Data — Kelompok **Chatbot-P.kemahasiswaan**) yang dirancang untuk memudahkan mahasiswa aktif maupun mahasiswa baru menelusuri informasi layanan kemahasiswaan tanpa harus membaca puluhan dokumen PDF secara manual.

- **Basis pengetahuan:** 34 dokumen resmi (D001–D034) — SOP cuti, pindah kuliah, KRS/PKRS, ijazah & transkrip, magang, MBKM, kerja praktik, seminar, ujian, tugas akhir, Pedoman Akademik 2025, Kalender Akademik 2026–2027, SK Standar Pelayanan 2026, dan panduan SIPANDU.
- **Indeks siap pakai:** hasil embedding tersimpan di folder `index/` (`9.78 MB`) sehingga aplikasi langsung siap digunakan di **Streamlit Community Cloud** tanpa memproses ulang PDF.

## Fitur Utama

<table>
  <tr>
    <td width="50%">
      <strong>🔎 Retrieval-Augmented Generation (RAG)</strong><br/>
      Potongan dokumen dicari menggunakan kemiripan kosinus (NumPy) dari indeks vektor pra-hitung.
    </td>
    <td width="50%">
      <strong>🛠️ Function Calling (3 Alat)</strong><br/>
      Model memilih otomatis antara <code>cari_dokumen</code>, <code>daftar_dokumen</code>, dan <code>baca_halaman</code>.
    </td>
  </tr>
  <tr>
    <td width="50%">
      <strong>📌 Sitasi Sumber Transparan</strong><br/>
      Setiap jawaban menyertakan nomor sitasi <code>[n]</code> beserta referensi dokumen dan nomor halaman.
    </td>
    <td width="50%">
      <strong>🛡️ Klarifikasi &amp; Guardrails</strong><br/>
      Meminta klarifikasi untuk pertanyaan ambigu, menolak topik di luar domain, dan tidak mengarang informasi.
    </td>
  </tr>
</table>

## Arsitektur

```mermaid
flowchart LR
    U[Mahasiswa] --> S[Streamlit UI]
    S --> A["jawab(): Agen Gemini + Alat"]
    A -->|ambigu / di luar domain| J[Respons Langsung]
    A -->|memanggil alat| T["cari_dokumen / daftar_dokumen / baca_halaman"]
    T --> V[("index/ (.json + .npy)")]
    V --> A
    A --> R["Jawaban + Sitasi [n]"]
    R --> S
```

## Menjalankan Secara Lokal

```bash
git clone https://github.com/Fadhillahrizqia/project_sains.git
cd project_sains
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Buat file `.env` di root proyek (jangan di-commit):

```env
GEMINI_API_KEY=isi_api_key_anda
```

Jalankan aplikasi:

```bash
streamlit run app.py
```

## Deploy di Streamlit Community Cloud (Gratis)

1. Push branch berisi `app.py`, `requirements.txt`, dan folder `index/` ke GitHub (folder `raw_data/` sudah di-ignore).
2. Buka [share.streamlit.io](https://share.streamlit.io) → **New app** → pilih repository, branch, dan file utama `app.py`.
3. Pada menu **Settings → Secrets**, tambahkan:
   ```toml
   GEMINI_API_KEY = "isi_api_key_anda"
   ```
4. Klik **Deploy**.

## Ringkasan Evaluasi

Pengujian dilakukan pada 6 kategori skenario (detail lengkap ada di [uji_prompt_v1.csv](uji_prompt_v1.csv)):

| Kategori | Benar / Total |
| :--- | :---: |
| Basic Information Query | 2 / 2 |
| Contextual Question | 1 / 2 |
| Multi-turn Conversation | 4 / 6 |
| Ambiguous Question | 2 / 2 |
| Out-of-Domain Question | 2 / 2 |
| Knowledge Limitation | 2 / 2 |
| **Total** | **13 / 16 (81%)** |

## Tim Pengembang

| Nama | NIM | Peran |
| :--- | :---: | :--- |
| Dimas Rizqia Hidayat | 1237050073 | Dataset Scraper & DevOps |
| Muhamad Khansa Khalifaturohman | 1247050115 | Tim Pengembang |
| Fadhillah Rizqia Arfin | 1237050056 | Chatbot & Antarmuka |

<div align="center">
  <br/>
  <sub>Catatan: jawaban chatbot bukan keputusan resmi. Untuk urusan penting, selalu konfirmasi ke bagian layanan kemahasiswaan.</sub>
</div>
