import json
import logging
import re
import google.generativeai as genai
from config import GEMINI_API_KEY

logger = logging.getLogger(__name__)

genai.configure(api_key=GEMINI_API_KEY)

MODEL = genai.GenerativeModel("gemini-flash-latest")

PROMPT = """Kamu adalah ahli gizi. Lihat foto makanan ini dan analisis.

Balas HANYA dalam format JSON valid seperti ini, tanpa teks lain, tanpa markdown backticks:

{
  "nama_makanan": "nama makanan yang terdeteksi (pakai nama Indonesia jika makanan lokal)",
  "estimasi_porsi": "deskripsi porsi, misal: 1 piring sedang / 1 mangkuk",
  "kalori": angka_estimasi_kalori,
  "protein_g": angka_estimasi_protein_gram,
  "karbo_g": angka_estimasi_karbohidrat_gram,
  "lemak_g": angka_estimasi_lemak_gram,
  "catatan": "catatan singkat jika ada, misal jika sulit dipastikan porsinya"
}

Jika gambar bukan makanan atau tidak jelas, isi nama_makanan dengan "TIDAK_TERDETEKSI" dan angka lain dengan 0.
Berikan estimasi terbaik meskipun tidak 100% presisi, karena tujuannya membantu tracking kalori harian, bukan nilai lab yang eksak.
"""

PROMPT_TEKS = """Kamu adalah ahli gizi. User lagi mengoreksi/menjelaskan makanan yang mereka makan lewat deskripsi teks (bukan foto), karena analisis foto sebelumnya kurang tepat.

Deskripsi dari user: "{deskripsi}"

Analisis deskripsi ini dan berikan estimasi nutrisinya berdasarkan pengetahuan umum tentang makanan (terutama makanan Indonesia kalau relevan). User biasanya AWAM soal gizi, jadi mereka cuma kasih tau nama/isi makanannya aja tanpa data kalori — itu wajar, tugas kamu yang hitungin estimasinya.

Balas HANYA dalam format JSON valid seperti ini, tanpa teks lain, tanpa markdown backticks:

{{
  "nama_makanan": "nama makanan yang diringkas dari deskripsi user",
  "estimasi_porsi": "deskripsi porsi yang diasumsikan, misal: 1 piring sedang / 1 mangkuk",
  "kalori": angka_estimasi_kalori,
  "protein_g": angka_estimasi_protein_gram,
  "karbo_g": angka_estimasi_karbohidrat_gram,
  "lemak_g": angka_estimasi_lemak_gram,
  "catatan": "catatan singkat, misal asumsi porsi yang dipakai"
}}

Kalau deskripsinya sama sekali bukan tentang makanan (ga bisa dianalisis), isi nama_makanan dengan "TIDAK_TERDETEKSI" dan angka lain dengan 0.
Kalau user ga sebutin porsi, asumsikan porsi wajar/standar buat orang dewasa satu kali makan.
Berikan estimasi terbaik meskipun ga presisi 100%, karena tujuannya bantu tracking kalori harian buat orang yang ga paham gizi.
"""


def _parse_response(response):
    text = response.text.strip()
    text = re.sub(r"^```json|^```|```$", "", text, flags=re.MULTILINE).strip()
    return json.loads(text)


def analisis_foto_makanan(image_bytes):
    """
    Kirim foto ke Gemini, dapatkan hasil analisis dalam bentuk dict.
    Return None jika gagal parsing.
    """
    response = None
    try:
        response = MODEL.generate_content([
            PROMPT,
            {"mime_type": "image/jpeg", "data": image_bytes}
        ])
        return _parse_response(response)
    except Exception:
        logger.error("=" * 60)
        logger.error("GAGAL ANALISIS FOTO MAKANAN — detail di bawah:")
        logger.exception("Traceback lengkap:")
        if response is not None:
            logger.error(f"Raw response dari Gemini: {getattr(response, 'text', response)}")
        logger.error("=" * 60)
        return None


def analisis_teks_makanan(deskripsi):
    """
    Kirim deskripsi teks makanan ke Gemini, dapatkan estimasi nutrisi dalam bentuk dict.
    Dipakai buat koreksi manual — user cukup jelasin nama/isi makanan, ga perlu tau angka gizinya.
    Return None jika gagal parsing.
    """
    response = None
    try:
        response = MODEL.generate_content(PROMPT_TEKS.format(deskripsi=deskripsi))
        return _parse_response(response)
    except Exception:
        logger.error("=" * 60)
        logger.error("GAGAL ANALISIS TEKS MAKANAN — detail di bawah:")
        logger.exception("Traceback lengkap:")
        if response is not None:
            logger.error(f"Raw response dari Gemini: {getattr(response, 'text', response)}")
        logger.error("=" * 60)
        return None