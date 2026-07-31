import json
import logging
import re
import google.generativeai as genai
from config import GEMINI_API_KEY

logger = logging.getLogger(__name__)

genai.configure(api_key=GEMINI_API_KEY)

MODEL = genai.GenerativeModel("gemini-flash-latest")

KONTEKS_TARGET = {
    "defisit": (
        "User lagi DEFISIT KALORI (mau turun berat badan). Prioritaskan makanan tinggi protein dan "
        "tinggi serat biar kenyang lama tapi kalorinya tetap terkontrol. Hindari gorengan berlebihan "
        "dan makanan tinggi gula. Porsi karbo dijaga secukupnya."
    ),
    "maintenance": (
        "User lagi MEMPERTAHANKAN berat badan (maintenance). Berikan menu seimbang antara protein, "
        "karbo, dan lemak, variatif dan ga terlalu ketat."
    ),
    "bulking": (
        "User lagi BULKING (mau naik berat badan/nambah massa otot). Prioritaskan makanan padat kalori "
        "dan tinggi protein, porsi karbo boleh lebih banyak buat bantu capai surplus kalori."
    ),
}

PROMPT_REKOMENDASI = """Kamu adalah ahli gizi yang bikin rencana menu makan harian buat orang Indonesia.

Konteks user:
- Target: {target}
- Kebutuhan/target kalori harian: {target_kalori:.0f} kkal
- Tanggal: {tanggal} (pakai ini biar menu hari ini beda dari hari-hari lain, jangan selalu kasih menu yang sama)

{konteks_target}

ATURAN PENTING soal jenis makanan (WAJIB dipatuhi):
- SEMUA menu harus makanan yang bisa dimasak SENDIRI DI RUMAH dengan bahan dan peralatan dapur biasa.
- Waktu masak & proses harus simpel, maksimal sekitar 30-45 menit total (termasuk potong, ungkep, masak).
- JANGAN kasih masakan yang butuh proses lama/rumit seperti rendang, opor yang diungkep lama, semur berjam-jam, atau masakan yang biasanya cuma dijual di restoran/rumah makan khusus (misal nasi padang komplit, masakan katering).
- Prioritaskan teknik masak cepat: rebus, kukus, tumis, goreng, bakar/panggang simpel, bukan yang perlu bumbu kompleks banyak tahap.
- Bahan-bahannya harus gampang ditemukan di warung/pasar biasa, bukan bahan khusus/susah dicari.

Buatkan rekomendasi menu makan untuk HARI INI, dengan makanan Indonesia yang umum dan gampang didapat/dimasak sendiri.
Total kalori dari sarapan + makan_siang + makan_malam harus mendekati target kalori harian di atas (boleh selisih sekitar 10%).
Camilan itu OPSIONAL buat user, kalorinya di luar total utama.

Balas HANYA dalam format JSON valid seperti ini, tanpa teks lain, tanpa markdown backticks:

{{
  "sarapan": {{"nama": "...", "porsi": "...", "kalori": angka, "protein_g": angka, "karbo_g": angka, "lemak_g": angka}},
  "makan_siang": {{"nama": "...", "porsi": "...", "kalori": angka, "protein_g": angka, "karbo_g": angka, "lemak_g": angka}},
  "makan_malam": {{"nama": "...", "porsi": "...", "kalori": angka, "protein_g": angka, "karbo_g": angka, "lemak_g": angka}},
  "camilan": [
    {{"nama": "...", "porsi": "...", "kalori": angka, "protein_g": angka, "karbo_g": angka, "lemak_g": angka}},
    {{"nama": "...", "porsi": "...", "kalori": angka, "protein_g": angka, "karbo_g": angka, "lemak_g": angka}}
  ],
  "catatan": "catatan singkat, misal alasan pemilihan menu ini buat target user"
}}

Kasih 2 opsi camilan. Pastikan variasi makanannya realistis buat orang Indonesia dan gampang dimasak sendiri, bukan makanan barat yang susah dicari maupun masakan restoran yang ribet.
"""


def _parse_response(response):
    text = response.text.strip()
    text = re.sub(r"^```json|^```|```$", "", text, flags=re.MULTILINE).strip()
    return json.loads(text)


def generate_rekomendasi(target, target_kalori, tanggal):
    """
    Minta AI generate rekomendasi menu makan harian berdasarkan target user (defisit/maintenance/bulking).
    Return dict berisi sarapan, makan_siang, makan_malam, camilan (list), catatan.
    Return None kalau gagal.
    """
    response = None
    try:
        prompt = PROMPT_REKOMENDASI.format(
            target=target,
            target_kalori=target_kalori,
            tanggal=tanggal,
            konteks_target=KONTEKS_TARGET.get(target, KONTEKS_TARGET["maintenance"]),
        )
        response = MODEL.generate_content(prompt)
        return _parse_response(response)
    except Exception:
        logger.error("=" * 60)
        logger.error("GAGAL GENERATE REKOMENDASI MAKANAN — detail di bawah:")
        logger.exception("Traceback lengkap:")
        if response is not None:
            logger.error(f"Raw response dari Gemini: {getattr(response, 'text', response)}")
        logger.error("=" * 60)
        return None