<div align="center">

# Tany.AI

### Asisten Akademik Berbasis *Agentic AI*

<p>
  <strong>Teman bertanya, merencanakan, dan memantau progres akademik</strong><br>
  untuk mahasiswa UIN Sunan Gunung Djati Bandung.
</p>

<p>
  <img src="https://img.shields.io/badge/Python-3.x-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Framework-Streamlit-FF4B4B?style=flat-square&logo=streamlit&logoColor=white" alt="Streamlit">
  <img src="https://img.shields.io/badge/AI-Gemini-4285F4?style=flat-square&logo=googlegemini&logoColor=white" alt="Google Gemini">
  <img src="https://img.shields.io/badge/Status-Beta-orange?style=flat-square" alt="Beta">
</p>

<p>
  <a href="#tentang">Tentang</a> ·
  <a href="#fitur-utama">Fitur</a> ·
  <a href="#arsitektur-dan-alur-kerja">Arsitektur</a> ·
  <a href="#instalasi">Instalasi</a> ·
  <a href="#batasan">Batasan</a>
</p>

</div>

---

## Tentang

**Tany.AI** adalah penasihat dan perencana akademik berbasis *agentic AI* yang membantu mahasiswa UIN Sunan Gunung Djati Bandung memahami prosedur akademik dan menyusun langkah kerja menuju target tertentu.

Informasi akademik sering kali tersebar di berbagai SOP, petunjuk teknis, dan panduan dalam format PDF. Mahasiswa perlu meluangkan waktu untuk menemukan ketentuan yang relevan, memahami isinya, lalu menerjemahkannya menjadi tindakan yang perlu dilakukan.

Tany.AI dirancang untuk menyederhanakan proses tersebut melalui dua kemampuan utama: **menjawab pertanyaan berdasarkan dokumen sumber** dan **membantu menyusun serta memantau rencana akademik**.

## Fitur Utama

<table>
  <tr>
    <td width="50%">
      <h3>💬 Tanya Jawab Bersumber</h3>
      Mengambil informasi dari koleksi <strong>34 dokumen</strong> yang telah diolah menjadi <strong>784 potongan</strong>. Jawaban disertai judul dokumen dan halaman sebagai rujukan.
    </td>
    <td width="50%">
      <h3>🗓️ Perencanaan Akademik</h3>
      Mengubah permintaan seperti <em>“Buatkan rencana sidang proposal dalam 2 bulan”</em> menjadi tahapan kegiatan dengan tanggal.
    </td>
  </tr>
  <tr>
    <td width="50%">
      <h3>📋 Papan Kanban</h3>
      Memantau tahapan dengan status <strong>Belum Mulai</strong>, <strong>Dikerjakan</strong>, dan <strong>Selesai</strong>. Status dapat diperbarui melalui tombol maupun percakapan.
    </td>
    <td width="50%">
      <h3>📅 Kalender dan Ekspor</h3>
      Melihat tenggat tahapan melalui kalender serta mengunduh rencana akademik dalam format Markdown.
    </td>
  </tr>
  <tr>
    <td colspan="2">
      <h3>🔎 Transparansi Langkah Agent</h3>
      Aktifkan fitur langkah agent melalui sidebar untuk melihat alat yang digunakan selama proses berlangsung.
    </td>
  </tr>
</table>

## Arsitektur dan Alur Kerja

Tany.AI menggunakan pendekatan *agentic AI*. Gemini menentukan alat yang perlu dipanggil berdasarkan kebutuhan pengguna, membaca hasilnya, kemudian memutuskan langkah berikutnya. Proses ini berjalan hingga maksimal **6 putaran**.

### Alat yang tersedia

| Alat | Tanggung jawab |
|:---|:---|
| `cari_dokumen` | Melakukan pencarian semantik menggunakan *embedding* dan *cosine similarity*. |
| `simpan_rencana` | Membuat atau merevisi rencana akademik. |
| `perbarui_progres` | Memperbarui status tahapan dalam rencana. |

### Diagram alur

```mermaid
flowchart LR
    U["Mahasiswa"] --> UI["Antarmuka Streamlit"]
    UI --> A["Agent Gemini"]
    A <--> C["cari_dokumen"]
    C <--> I[("Indeks 34 dokumen")]
    A <--> R["simpan_rencana / perbarui_progres"]
    R <--> D[("data_rencana")]
    A --> UI
```

> **Catatan perhitungan tanggal:** tanggal setiap tahapan dihitung oleh kode dengan membagi rentang waktu secara merata dari tanggal saat ini hingga tanggal target. Tanggal tersebut bukan hasil prediksi model.

### Model AI

| Kebutuhan | Model |
|:---|:---|
| Percakapan dan pengambilan keputusan agent | `gemini-3.1-flash-lite` |
| Pembuatan embedding dokumen | `gemini-embedding-001` |

## Instalasi

### Prasyarat

- Python
- Git
- Google Gemini API Key

### 1. Clone repositori

```bash
git clone https://github.com/dimaswae/Tany.ai-beta
cd Tany.ai-beta
```

### 2. Buat dan aktifkan virtual environment

**Windows (PowerShell / Command Prompt):**

```bash
python -m venv .venv
.venv\Scripts\activate
```

**Linux / macOS:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Instal dependensi

```bash
pip install -r requirements.txt
```

### 4. Konfigurasi API Key

Buat file `.env` di direktori utama proyek, kemudian isi dengan API Key Gemini milik Anda:

```env
GEMINI_API_KEY=isi_api_key_anda
```

**Penting:** jangan mengunggah atau melakukan *commit* file `.env` ke repositori publik. Jaga API Key agar tidak dapat diakses pihak lain.

### 5. Jalankan aplikasi

```bash
streamlit run app.py
```

Setelah perintah dijalankan, Streamlit akan menampilkan alamat lokal aplikasi pada terminal.

## Deployment

Aplikasi dapat dijalankan melalui **Streamlit Community Cloud**.

1. Hubungkan repositori GitHub proyek ke Streamlit Community Cloud.
2. Pilih berkas utama aplikasi: `app.py`.
3. Tambahkan variabel `GEMINI_API_KEY` melalui bagian **Secrets** pada pengaturan aplikasi.
4. Deploy aplikasi.

Pastikan konfigurasi rahasia diatur melalui Secrets dan tidak ditulis langsung ke dalam kode sumber.

## Struktur Proyek

```text
Tany.ai-beta/
├── app.py          # Antarmuka aplikasi Streamlit
├── asisten.py      # Loop agent Gemini dan definisi alat
├── rencana.py      # Penyimpanan dan pembaruan rencana akademik
├── gaya.py         # CSS, kalender, dan ringkasan tampilan
├── tany/           # Pemuat indeks dokumen
└── index/          # Embedding dokumen dan manifest indeks
```

## Batasan dan Catatan Penggunaan

Tany.AI merupakan alat bantu, bukan pengganti informasi atau keputusan resmi pihak kampus. Perhatikan beberapa batasan berikut:

- **Tanggal rencana bersifat rekomendasi.** Jadwal yang dihasilkan merupakan saran perencanaan, bukan jadwal resmi kampus.
- **Jawaban perlu diverifikasi.** Model AI dapat menghasilkan jawaban yang keliru. Periksa kembali dokumen dan halaman sumber yang disertakan.
- **Penyimpanan rencana bersifat lokal.** Data rencana disimpan dalam file lokal dan dapat hilang ketika server cloud mengalami *restart*.
- **Belum menggunakan autentikasi pengguna.** Siapa pun yang memiliki tautan ruang aplikasi dapat mengaksesnya.

Gunakan Tany.AI sebagai pendamping untuk memahami informasi dan mengatur tahapan akademik. Untuk keputusan penting, tetap jadikan dokumen resmi dan pihak kampus sebagai acuan utama.

## Pengembang

<div align="center">

**Dimas Rizqia Hidayat**  
Teknik Informatika · UIN Sunan Gunung Djati Bandung

</div>

---

<div align="center">
  <sub>Tany.AI — Membantu memahami prosedur, menyusun rencana, dan memantau progres akademik.</sub>
</div>