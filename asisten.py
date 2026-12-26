"""Agent Tany.AI: Gemini API + function calling di atas index dokumen kampus."""

import numpy as np
from google import genai
from google.genai import types

from rencana import hari_ini, perbarui_progres, ringkas_rencana, simpan_rencana
from tany.knowledge import Gudang

MODEL_CHAT = "gemini-3.1-flash-lite"
MODEL_EMBEDDING = "gemini-embedding-001"
MAKSIMAL_LANGKAH = 6

PROMPT_SISTEM = """Kamu Tany.AI, penasihat dan perencana akademik mahasiswa UIN Sunan Gunung Djati Bandung.
Hari ini tanggal {hari_ini}.

Aturan:
1. Pertanyaan akademik: selalu pakai cari_dokumen dulu. Jawab hanya dari hasilnya dan cantumkan nomor sumber seperti [1].
2. Jika mahasiswa minta rencana: (a) cari syarat dan prosedurnya dengan cari_dokumen, boleh lebih dari sekali,
   (b) panggil simpan_rencana dengan tahapan berurutan sesuai dokumen; isi rincian dengan berkas dan tindakan,
   (c) jawab singkat saja dan arahkan ke menu Rencanaku di sisi kiri. Jangan menyalin seluruh rencana ke chat.
3. Jika target waktu belum disebut, tanyakan dulu. Jangan berasumsi.
4. Tanggal pada jadwal adalah saran, bukan tanggal resmi kampus. Katakan itu kepada mahasiswa.
5. Jika jawabannya tidak ada di dokumen, katakan terus terang. Jangan mengarang.
6. Gunakan bahasa Indonesia yang ringkas dan jelas.
7. Jika mahasiswa melaporkan kemajuan (misalnya proposal sudah ditandatangani), panggil perbarui_progres
   pada tahapan terkait: status selesai jika sudah beres, proses jika sedang dikerjakan. Jika ragu, tanyakan.
8. Untuk mengubah rencana yang ada, panggil simpan_rencana dengan id_rencana miliknya.

Rencana mahasiswa saat ini:
{daftar_rencana}"""

DAFTAR_ALAT = types.Tool(
    function_declarations=[
        types.FunctionDeclaration(
            name="cari_dokumen",
            description="Mencari potongan dokumen resmi kampus (SOP, juknis, panduan akademik).",
            parameters=types.Schema(
                type="OBJECT",
                properties={"pertanyaan": types.Schema(type="STRING")},
                required=["pertanyaan"],
            ),
        ),
        types.FunctionDeclaration(
            name="simpan_rencana",
            description="Membuat atau merevisi artefak rencana bertanggal (papan Kanban) untuk mahasiswa.",
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "judul": types.Schema(type="STRING"),
                    "tanggal_target": types.Schema(type="STRING", description="Format YYYY-MM-DD"),
                    "tahapan": types.Schema(
                        type="ARRAY",
                        items=types.Schema(
                            type="OBJECT",
                            properties={
                                "nama": types.Schema(type="STRING"),
                                "rincian": types.Schema(type="ARRAY", items=types.Schema(type="STRING")),
                            },
                            required=["nama", "rincian"],
                        ),
                    ),
                    "id_rencana": types.Schema(type="STRING", description="Isi hanya saat merevisi"),
                },
                required=["judul", "tanggal_target", "tahapan"],
            ),
        ),
        types.FunctionDeclaration(
            name="perbarui_progres",
            description="Memindahkan tahapan rencana di papan Kanban: belum, proses, atau selesai.",
            parameters=types.Schema(
                type="OBJECT",
                properties={
                    "id_rencana": types.Schema(type="STRING"),
                    "nomor_tahapan": types.Schema(type="ARRAY", items=types.Schema(type="INTEGER")),
                    "status": types.Schema(type="STRING", enum=["belum", "proses", "selesai"]),
                },
                required=["id_rencana", "nomor_tahapan", "status"],
            ),
        ),
    ]
)


def muat_gudang() -> Gudang:
    gudang = Gudang()
    gudang.muat_dari_index(MODEL_EMBEDDING)
    if gudang.config_error:
        raise RuntimeError(gudang.config_error)
    return gudang


def cari_dokumen(client, gudang, pertanyaan, sumber_terpakai, jumlah_hasil=5) -> str:
    respons = client.models.embed_content(
        model=MODEL_EMBEDDING,
        contents=pertanyaan,
        config=types.EmbedContentConfig(task_type="RETRIEVAL_QUERY"),
    )
    vektor_pertanyaan = np.array(respons.embeddings[0].values, dtype="float32")
    vektor_pertanyaan /= np.linalg.norm(vektor_pertanyaan)
    skor_kemiripan = gudang.vektor @ vektor_pertanyaan

    potongan_teks = []
    for indeks in np.argsort(-skor_kemiripan)[:jumlah_hasil]:
        potongan = gudang.chunks[indeks]
        sumber_terpakai.append(potongan["sumber"])
        potongan_teks.append(f"[{len(sumber_terpakai)}] ({potongan['sumber']})\n{potongan['teks']}")
    return "\n\n".join(potongan_teks)


def jawab(client, gudang, pertanyaan, ruang):
    """Loop agent: model memilih alat, membaca hasilnya, lalu memutuskan langkah berikutnya."""
    percakapan = [
        types.Content(
            role="user" if pesan["role"] == "user" else "model",
            parts=[types.Part(text=pesan["content"])],
        )
        for pesan in ruang["riwayat"][-6:]
    ]
    percakapan.append(types.Content(role="user", parts=[types.Part(text=pertanyaan)]))
    daftar_rencana = "\n\n".join(ringkas_rencana(rencana) for rencana in ruang["rencana"]) or "Belum ada."
    konfigurasi = types.GenerateContentConfig(
        system_instruction=PROMPT_SISTEM.format(
            hari_ini=hari_ini().isoformat(), daftar_rencana=daftar_rencana
        ),
        tools=[DAFTAR_ALAT],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        temperature=0.2,
    )

    jejak_alat = []
    sumber_terpakai = []
    for _ in range(MAKSIMAL_LANGKAH):
        respons = client.models.generate_content(model=MODEL_CHAT, contents=percakapan, config=konfigurasi)
        panggilan_alat = respons.function_calls
        if not panggilan_alat:
            return respons.text or "Maaf, jawaban kosong. Coba ulangi.", jejak_alat, sumber_terpakai

        percakapan.append(respons.candidates[0].content)
        bagian_hasil = []
        for panggilan in panggilan_alat:
            argumen = dict(panggilan.args)
            jejak_alat.append(f"{panggilan.name}({argumen})")
            try:
                if panggilan.name == "cari_dokumen":
                    hasil = cari_dokumen(client, gudang, argumen["pertanyaan"], sumber_terpakai)
                elif panggilan.name == "simpan_rencana":
                    hasil = simpan_rencana(ruang, **argumen)
                elif panggilan.name == "perbarui_progres":
                    hasil = perbarui_progres(ruang, **argumen)
                else:
                    hasil = "Alat tidak dikenal."
            except (KeyError, ValueError, TypeError) as kesalahan:
                hasil = f"Argumen tidak valid: {kesalahan}"
            bagian_hasil.append(
                types.Part(
                    function_response=types.FunctionResponse(
                        id=panggilan.id, name=panggilan.name, response={"result": hasil}
                    )
                )
            )
        percakapan.append(types.Content(role="user", parts=bagian_hasil))

    return "Langkah agent sudah mencapai batas. Coba persempit pertanyaannya.", jejak_alat, sumber_terpakai
