import os
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
TELEGRAM_PROXY = os.getenv("TELEGRAM_PROXY")  # opsional, isi kalau butuh proxy/VPN lokal, contoh: http://127.0.0.1:7890

_allowed_raw = os.getenv("ALLOWED_USER_IDS", "")
ALLOWED_USER_IDS = [int(x.strip()) for x in _allowed_raw.split(",") if x.strip()]
# Kalau ALLOWED_USER_IDS DAN belum ada user di database allowed_users, bot terbuka buat siapa aja

_admin_raw = os.getenv("ADMIN_USER_ID", "")
ADMIN_USER_ID = int(_admin_raw) if _admin_raw.strip() else None
# Isi ini dengan Telegram ID kamu sendiri biar bisa approve/tolak permintaan akses temen lewat /mintaakses

_data_dir = "/app/data" if os.path.isdir("/app/data") else os.path.dirname(__file__)
DB_PATH = os.path.join(_data_dir, "kalori_bot.db")

if not TELEGRAM_BOT_TOKEN:
    raise ValueError("TELEGRAM_BOT_TOKEN belum diisi di file .env")
if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY belum diisi di file .env")