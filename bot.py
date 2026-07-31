import logging
import asyncio
import datetime
from zoneinfo import ZoneInfo
from telegram import (
    Update, ReplyKeyboardMarkup, ReplyKeyboardRemove,
    InlineKeyboardButton, InlineKeyboardMarkup, BotCommand
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler, ConversationHandler,
    ContextTypes, filters, CallbackQueryHandler, TypeHandler, ApplicationHandlerStop
)

from config import TELEGRAM_BOT_TOKEN, TELEGRAM_PROXY, ALLOWED_USER_IDS, ADMIN_USER_ID
import db
import calorie_calc
import vision
import rekomendasi

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# --- State untuk ConversationHandler /profil ---
BERAT, TINGGI, UMUR, GENDER, AKTIVITAS, TARGET, TARGET_BERAT = range(7)


async def cek_akses(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Restriksi akses bot cuma buat user yang diizinkan (statis dari .env ATAU lewat /mintaakses)."""
    if not ALLOWED_USER_IDS and not ADMIN_USER_ID:
        return  # ga ada restriksi sama sekali dikonfigurasi = akses terbuka

    user_id = update.effective_user.id if update.effective_user else None
    if user_id is None:
        return

    # Admin selalu punya akses, termasuk buat approve/tolak permintaan
    if ADMIN_USER_ID and user_id == ADMIN_USER_ID:
        return

    # Command /mintaakses harus selalu bisa diakses meski user belum diizinkan
    if update.message and update.message.text and update.message.text.startswith("/mintaakses"):
        return
    if update.message and update.message.text and update.message.text.startswith("/start"):
        return

    if user_id in ALLOWED_USER_IDS or db.is_user_allowed(user_id):
        return

    if update.message:
        if ADMIN_USER_ID:
            await update.message.reply_text(
                "🚫 Bot ini private. Ketik /mintaakses buat minta izin ke admin."
            )
        else:
            await update.message.reply_text("🚫 Maaf, bot ini private dan cuma bisa dipakai orang tertentu.")
    elif update.callback_query:
        await update.callback_query.answer("Akses ditolak.", show_alert=True)
    raise ApplicationHandlerStop


async def minta_akses(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    telegram_id = user.id

    if telegram_id in ALLOWED_USER_IDS or db.is_user_allowed(telegram_id):
        await update.message.reply_text("Kamu udah punya akses kok! Ketik /menu buat mulai.")
        return

    if not ADMIN_USER_ID:
        await update.message.reply_text(
            "Maaf, fitur minta akses belum diaktifkan sama admin bot ini."
        )
        return

    nama = user.full_name or (f"@{user.username}" if user.username else str(telegram_id))
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ Izinkan", callback_data=f"akses_izinkan:{telegram_id}"),
        InlineKeyboardButton("❌ Tolak", callback_data=f"akses_tolak:{telegram_id}"),
    ]])

    try:
        await context.bot.send_message(
            chat_id=ADMIN_USER_ID,
            text=(
                f"🔔 Permintaan akses baru!\n\n"
                f"Nama: {nama}\n"
                f"Username: @{user.username or '-'}\n"
                f"Telegram ID: {telegram_id}\n\n"
                f"Izinkan orang ini pakai bot?"
            ),
            reply_markup=keyboard,
        )
        await update.message.reply_text("✅ Permintaan akses udah dikirim ke admin. Tunggu persetujuan ya!")
    except Exception:
        logger.exception("Gagal kirim permintaan akses ke admin")
        await update.message.reply_text("Waduh, gagal kirim permintaan ke admin. Coba lagi nanti ya.")


async def akses_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query

    if not ADMIN_USER_ID or update.effective_user.id != ADMIN_USER_ID:
        await query.answer("Cuma admin yang bisa approve/tolak.", show_alert=True)
        return

    await query.answer()
    action, target_id_str = query.data.split(":")
    target_id = int(target_id_str)

    if action == "akses_izinkan":
        db.add_allowed_user(target_id)
        await query.edit_message_text(query.message.text + "\n\n✅ DIIZINKAN")
        try:
            await context.bot.send_message(
                chat_id=target_id,
                text="🎉 Akses kamu udah diizinkan sama admin! Ketik /menu buat mulai."
            )
        except Exception:
            logger.warning(f"Gagal kasih notif approve ke {target_id}")
    elif action == "akses_tolak":
        await query.edit_message_text(query.message.text + "\n\n❌ DITOLAK")
        try:
            await context.bot.send_message(
                chat_id=target_id,
                text="Maaf, permintaan akses kamu ditolak sama admin."
            )
        except Exception:
            logger.warning(f"Gagal kasih notif tolak ke {target_id}")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Halo! Aku bot pelacak kalori 🍽️\n\n"
        "Ketik /menu buat lihat semua yang bisa aku bantu, dengan tombol biar gampang.\n\n"
        "Atau langsung mulai dengan /profil buat setup data diri kamu!\n\n"
        "(Kalau muncul pesan 'bot ini private', ketik /mintaakses buat minta izin ke admin)"
    )


# ===================== SETUP PROFIL =====================

async def profil_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Yuk setup profil kamu dulu.\nBerapa berat badan kamu sekarang (kg)? Contoh: 70",
        reply_markup=ReplyKeyboardRemove()
    )
    return BERAT


async def profil_berat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        context.user_data["berat_kg"] = float(update.message.text.replace(",", "."))
    except ValueError:
        await update.message.reply_text("Masukkan angka yang valid ya, contoh: 70")
        return BERAT
    await update.message.reply_text("Berapa tinggi badan kamu (cm)? Contoh: 170")
    return TINGGI


async def profil_tinggi(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        context.user_data["tinggi_cm"] = float(update.message.text.replace(",", "."))
    except ValueError:
        await update.message.reply_text("Masukkan angka yang valid ya, contoh: 170")
        return TINGGI
    await update.message.reply_text("Berapa umur kamu?")
    return UMUR


async def profil_umur(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        context.user_data["umur"] = int(update.message.text)
    except ValueError:
        await update.message.reply_text("Masukkan angka yang valid ya, contoh: 22")
        return UMUR
    keyboard = [["L (Laki-laki)", "P (Perempuan)"]]
    await update.message.reply_text(
        "Jenis kelamin?",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
    )
    return GENDER


async def profil_gender(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.upper()
    gender = "L" if text.startswith("L") else "P"
    context.user_data["gender"] = gender

    keyboard = [
        ["Jarang olahraga"],
        ["Olahraga ringan (1-3x/minggu)"],
        ["Olahraga sedang (3-5x/minggu)"],
        ["Olahraga berat (6-7x/minggu)"],
        ["Atlet/sangat berat"],
    ]
    await update.message.reply_text(
        "Seberapa aktif kamu sehari-hari?",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
    )
    return AKTIVITAS


AKTIVITAS_MAP = {
    "Jarang olahraga": "sedentary",
    "Olahraga ringan (1-3x/minggu)": "ringan",
    "Olahraga sedang (3-5x/minggu)": "sedang",
    "Olahraga berat (6-7x/minggu)": "berat",
    "Atlet/sangat berat": "sangat_berat",
}


async def profil_aktivitas(update: Update, context: ContextTypes.DEFAULT_TYPE):
    pilihan = update.message.text
    context.user_data["aktivitas"] = AKTIVITAS_MAP.get(pilihan, "sedentary")

    keyboard = [["Turun berat badan (defisit)"], ["Pertahankan berat (maintenance)"], ["Naik berat badan (bulking)"]]
    await update.message.reply_text(
        "Apa tujuan kamu?",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True)
    )
    return TARGET


TARGET_MAP = {
    "Turun berat badan (defisit)": "defisit",
    "Pertahankan berat (maintenance)": "maintenance",
    "Naik berat badan (bulking)": "bulking",
}


async def profil_target(update: Update, context: ContextTypes.DEFAULT_TYPE):
    pilihan = update.message.text
    target = TARGET_MAP.get(pilihan, "maintenance")
    context.user_data["target"] = target

    if target == "maintenance":
        context.user_data["target_berat_kg"] = None
        return await simpan_profil_final(update, context)

    label = "diturunkan" if target == "defisit" else "dinaikkan"
    await update.message.reply_text(
        f"Target berat badan yang mau kamu capai berapa kg? (berat yang mau {label})\n"
        f"Contoh: 65",
        reply_markup=ReplyKeyboardRemove()
    )
    return TARGET_BERAT


async def profil_target_berat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        context.user_data["target_berat_kg"] = float(update.message.text.replace(",", "."))
    except ValueError:
        await update.message.reply_text("Masukkan angka yang valid ya, contoh: 65")
        return TARGET_BERAT
    return await simpan_profil_final(update, context)


async def simpan_profil_final(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ud = context.user_data
    target = ud["target"]

    tdee = calorie_calc.hitung_tdee(ud["berat_kg"], ud["tinggi_cm"], ud["umur"], ud["gender"], ud["aktivitas"])
    target_kalori = calorie_calc.hitung_target_kalori(tdee, target)

    db.save_user_profile(
        telegram_id=update.effective_user.id,
        berat_kg=ud["berat_kg"],
        tinggi_cm=ud["tinggi_cm"],
        umur=ud["umur"],
        gender=ud["gender"],
        aktivitas=ud["aktivitas"],
        target=target,
        tdee=tdee,
        target_kalori=target_kalori,
        target_berat_kg=ud.get("target_berat_kg"),
    )

    db.add_weight_log(update.effective_user.id, ud["berat_kg"])

    pesan = (
        f"Profil kamu sudah disimpan! ✅\n\n"
        f"🔥 Kebutuhan kalori harian (TDEE): {tdee:.0f} kkal\n"
        f"🎯 Target kalori harian: {target_kalori:.0f} kkal\n\n"
    )
    if target == "defisit":
        pesan += "Itu artinya kamu defisit sekitar 500 kkal/hari untuk turun ~0.5 kg/minggu.\n"
    elif target == "bulking":
        pesan += "Itu artinya kamu surplus sekitar 500 kkal/hari untuk naik ~0.5 kg/minggu.\n"

    target_berat_kg = ud.get("target_berat_kg")
    if target_berat_kg:
        minggu = calorie_calc.estimasi_waktu_capai_target(ud["berat_kg"], target_berat_kg)
        if minggu:
            pesan += f"📅 Estimasi waktu capai {target_berat_kg} kg: ~{minggu} minggu (dengan laju 0.5 kg/minggu)\n"
    pesan += "\nSekarang kirim foto makanan apa aja, aku bakal hitungin kalorinya! 📸"

    await update.message.reply_text(pesan, reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END


async def profil_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Setup profil dibatalkan.", reply_markup=ReplyKeyboardRemove())
    return ConversationHandler.END


# ===================== FOTO MAKANAN =====================

async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_id = update.effective_user.id
    profile = db.get_user_profile(telegram_id)

    if not profile:
        await update.message.reply_text(
            "Kamu belum setup profil. Ketik /profil dulu ya sebelum mulai tracking kalori."
        )
        return

    await update.message.reply_text("Lagi analisis foto makanannya... ⏳")

    photo_file = await update.message.photo[-1].get_file()
    image_bytes = await photo_file.download_as_bytearray()

    try:
        hasil = await asyncio.wait_for(
            asyncio.to_thread(vision.analisis_foto_makanan, bytes(image_bytes)),
            timeout=45
        )
    except asyncio.TimeoutError:
        await update.message.reply_text(
            "⏱️ AI-nya lagi lambat banget respon (lebih dari 45 detik), kemungkinan lagi rame/kena rate limit.\n"
            "Coba kirim ulang fotonya beberapa saat lagi ya."
        )
        return

    if not hasil or hasil.get("nama_makanan") == "TIDAK_TERDETEKSI":
        await update.message.reply_text(
            "Maaf, aku ga bisa kenalin makanan di foto ini 😅\n"
            "Coba foto lebih jelas, atau kirim aku nama makanannya secara manual."
        )
        return

    log_id = db.add_food_log(
        telegram_id=telegram_id,
        nama_makanan=hasil["nama_makanan"],
        kalori=hasil.get("kalori", 0),
        protein=hasil.get("protein_g", 0),
        karbo=hasil.get("karbo_g", 0),
        lemak=hasil.get("lemak_g", 0),
    )

    total_hari_ini = db.get_today_total(telegram_id)
    target_kalori = profile["target_kalori"]
    sisa = target_kalori - total_hari_ini["kalori"]

    pesan = (
        f"🍽️ {hasil['nama_makanan']} ({hasil.get('estimasi_porsi', '')})\n\n"
        f"🔥 Kalori: {hasil.get('kalori', 0):.0f} kkal\n"
        f"🥩 Protein: {hasil.get('protein_g', 0):.0f} g\n"
        f"🍚 Karbo: {hasil.get('karbo_g', 0):.0f} g\n"
        f"🧈 Lemak: {hasil.get('lemak_g', 0):.0f} g\n\n"
        f"📊 Total hari ini: {total_hari_ini['kalori']:.0f} / {target_kalori:.0f} kkal\n"
    )

    if sisa >= 0:
        pesan += f"✅ Sisa kalori: {sisa:.0f} kkal"
    else:
        pesan += f"⚠️ Sudah lebih {abs(sisa):.0f} kkal dari target"

    if hasil.get("catatan"):
        pesan += f"\n\n💡 {hasil['catatan']}"

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔧 Salah? Koreksi manual", callback_data=f"koreksi:{log_id}")]
    ])

    await update.message.reply_text(pesan, reply_markup=keyboard)


# ===================== KOREKSI MANUAL =====================

async def koreksi_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    log_id = query.data.split(":")[1]
    context.user_data["koreksi_log_id"] = log_id

    await query.message.reply_text(
        "Oke, coba jelasin makanan yang sebenarnya kamu makan (ga perlu tau kalorinya, aku yang itung).\n\n"
        "Contoh: \"Nasi putih, ayam goreng, tempe orek, sayur tumis\"\n"
        "Atau: \"Indomie goreng pakai telur ceplok\"\n\n"
        "Semakin detail (jenis makanan, kira-kira porsinya), semakin akurat estimasinya."
    )


async def proses_koreksi(update: Update, context: ContextTypes.DEFAULT_TYPE):
    log_id = context.user_data.pop("koreksi_log_id")
    teks = update.message.text.strip()
    parts = [p.strip() for p in teks.split(",")]

    # Kalau user ketik format manual "Nama, angka_kalori, ..." (buat yang emang tau angkanya)
    if len(parts) >= 2:
        try:
            kalori_manual = float(parts[1])
        except ValueError:
            kalori_manual = None

        if kalori_manual is not None:
            nama = parts[0]
            protein = float(parts[2]) if len(parts) > 2 else 0
            karbo = float(parts[3]) if len(parts) > 3 else 0
            lemak = float(parts[4]) if len(parts) > 4 else 0
            db.update_food_log(log_id, nama, kalori_manual, protein, karbo, lemak)
            await kirim_konfirmasi_koreksi(update, nama, kalori_manual)
            return

    # Selain itu, anggap seluruh teks adalah deskripsi makanan — biar AI yang hitungin
    await update.message.reply_text("Oke, lagi ngitung estimasi kalorinya... ⏳")

    try:
        hasil = await asyncio.wait_for(
            asyncio.to_thread(vision.analisis_teks_makanan, teks),
            timeout=45
        )
    except asyncio.TimeoutError:
        context.user_data["koreksi_log_id"] = log_id
        await update.message.reply_text(
            "⏱️ AI-nya lagi lambat banget respon (lebih dari 45 detik), kemungkinan lagi rame/kena rate limit.\n"
            "Coba ketik ulang koreksinya beberapa saat lagi ya."
        )
        return

    if not hasil or hasil.get("nama_makanan") == "TIDAK_TERDETEKSI":
        context.user_data["koreksi_log_id"] = log_id  # biar user bisa coba lagi
        await update.message.reply_text(
            "Maaf, aku belum bisa estimasi dari deskripsi itu 😅\n"
            "Coba jelasin lebih detail, misal jenis makanannya apa aja dan kira-kira porsinya."
        )
        return

    db.update_food_log(
        log_id,
        hasil["nama_makanan"],
        hasil.get("kalori", 0),
        hasil.get("protein_g", 0),
        hasil.get("karbo_g", 0),
        hasil.get("lemak_g", 0),
    )

    await kirim_konfirmasi_koreksi(update, hasil["nama_makanan"], hasil.get("kalori", 0), hasil.get("catatan"))


async def kirim_konfirmasi_koreksi(update: Update, nama, kalori, catatan=None):
    telegram_id = update.effective_user.id
    total = db.get_today_total(telegram_id)
    profile = db.get_user_profile(telegram_id)
    target_kalori = profile["target_kalori"]
    sisa = target_kalori - total["kalori"]

    pesan = (
        f"✅ Koreksi tersimpan: {nama} — {kalori:.0f} kkal\n\n"
        f"📊 Total hari ini: {total['kalori']:.0f} / {target_kalori:.0f} kkal\n"
    )
    pesan += f"Sisa: {sisa:.0f} kkal" if sisa >= 0 else f"Lebih {abs(sisa):.0f} kkal dari target"

    if catatan:
        pesan += f"\n\n💡 {catatan}"

    await update.message.reply_text(pesan)


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if "koreksi_log_id" in context.user_data:
        await proses_koreksi(update, context)
    # kalau bukan lagi proses koreksi, abaikan pesan teks bebas (biar ga spam balasan)


# ===================== COMMAND LAIN =====================

def build_pesan_profil(telegram_id):
    profile = db.get_user_profile(telegram_id)
    if not profile:
        return "Kamu belum setup profil. Ketik /profil dulu ya."

    gender_label = "Laki-laki" if profile["gender"] == "L" else "Perempuan"
    aktivitas_label = calorie_calc.AKTIVITAS_LABEL.get(profile["aktivitas"], profile["aktivitas"])
    target_label = {"defisit": "Turun berat badan (defisit)", "maintenance": "Pertahankan berat (maintenance)", "bulking": "Naik berat badan (bulking)"}.get(profile["target"], profile["target"])

    pesan = (
        f"👤 Profil kamu:\n\n"
        f"⚖️ Berat: {profile['berat_kg']} kg\n"
        f"📏 Tinggi: {profile['tinggi_cm']} cm\n"
        f"🎂 Umur: {profile['umur']} tahun\n"
        f"⚧ Gender: {gender_label}\n"
        f"🏃 Aktivitas: {aktivitas_label}\n"
        f"🎯 Tujuan: {target_label}\n\n"
        f"🔥 TDEE: {profile['tdee']:.0f} kkal\n"
        f"📊 Target kalori harian: {profile['target_kalori']:.0f} kkal\n"
    )

    target_berat_kg = profile.get("target_berat_kg")
    if target_berat_kg:
        minggu = calorie_calc.estimasi_waktu_capai_target(profile["berat_kg"], target_berat_kg)
        pesan += f"\n🏁 Target berat: {target_berat_kg} kg"
        if minggu:
            pesan += f"\n📅 Estimasi waktu tersisa: ~{minggu} minggu (dengan laju 0.5 kg/minggu)"

    pesan += "\n\nMau update? Ketik /profil buat isi ulang, atau /berat <angka> buat update berat aja."
    return pesan


async def lihat_profil(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(build_pesan_profil(update.effective_user.id))


def build_pesan_hari_ini(telegram_id):
    profile = db.get_user_profile(telegram_id)
    if not profile:
        return "Kamu belum setup profil. Ketik /profil dulu ya."

    logs = db.get_today_logs(telegram_id)
    total = db.get_today_total(telegram_id)

    if not logs:
        return "Belum ada makanan yang dicatat hari ini. Kirim foto makanan yuk!"

    pesan = "📋 Makanan hari ini:\n\n"
    for log in logs:
        pesan += f"• {log['nama_makanan']} — {log['kalori']:.0f} kkal\n"

    target_kalori = profile["target_kalori"]
    sisa = target_kalori - total["kalori"]

    pesan += (
        f"\n📊 Total: {total['kalori']:.0f} / {target_kalori:.0f} kkal\n"
        f"🥩 Protein: {total['protein']:.0f}g | 🍚 Karbo: {total['karbo']:.0f}g | 🧈 Lemak: {total['lemak']:.0f}g\n"
    )
    pesan += f"✅ Sisa: {sisa:.0f} kkal" if sisa >= 0 else f"⚠️ Lebih {abs(sisa):.0f} kkal dari target"
    return pesan


async def hari_ini(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(build_pesan_hari_ini(update.effective_user.id))


def build_pesan_rekomendasi(data, profile):
    target_label = {
        "defisit": "Turun berat badan (defisit)",
        "maintenance": "Pertahankan berat (maintenance)",
        "bulking": "Naik berat badan (bulking)",
    }.get(profile["target"], profile["target"])

    def format_item(item, emoji):
        nama = item.get("nama", "Menu")
        return (
            f"{emoji} {nama} ({item.get('porsi', '')})\n"
            f"   🔥 {item.get('kalori', 0):.0f} kkal | "
            f"🥩 {item.get('protein_g', 0):.0f}g | "
            f"🍚 {item.get('karbo_g', 0):.0f}g | "
            f"🧈 {item.get('lemak_g', 0):.0f}g\n"
        )

    sarapan = data.get("sarapan", {})
    makan_siang = data.get("makan_siang", {})
    makan_malam = data.get("makan_malam", {})

    total_kalori = (
        sarapan.get("kalori", 0)
        + makan_siang.get("kalori", 0)
        + makan_malam.get("kalori", 0)
    )

    pesan = f"🍽️ Rekomendasi Menu Hari Ini\nTarget: {target_label}\n\n"
    pesan += "☀️ Sarapan\n" + format_item(sarapan, "🍳") + "\n"
    pesan += "🌤️ Makan Siang\n" + format_item(makan_siang, "🍛") + "\n"
    pesan += "🌙 Makan Malam\n" + format_item(makan_malam, "🍲") + "\n"

    if data.get("camilan"):
        pesan += "🍪 Camilan (opsional)\n"
        for c in data["camilan"]:
            pesan += format_item(c, "•")
        pesan += "\n"

    pesan += f"📊 Total menu utama: ~{total_kalori:.0f} kkal (target: {profile['target_kalori']:.0f} kkal)\n"

    if data.get("catatan"):
        pesan += f"\n💡 {data['catatan']}"

    return pesan


async def kirim_rekomendasi(telegram_id, message, context: ContextTypes.DEFAULT_TYPE):
    profile = db.get_user_profile(telegram_id)

    if not profile:
        await message.reply_text("Kamu belum setup profil. Ketik /profil dulu ya.")
        return

    tanggal = db.tanggal_hari_ini()
    cached = db.get_cached_recommendation(telegram_id, tanggal)

    # Cache cuma dipakai kalau target profil SEKARANG masih sama kayak pas cache dibuat
    if cached and cached.get("_target") == profile["target"]:
        await message.reply_text(build_pesan_rekomendasi(cached, profile))
        return

    await message.reply_text("Lagi nyusun rekomendasi menu buat hari ini... ⏳")

    try:
        hasil = await asyncio.wait_for(
            asyncio.to_thread(
                rekomendasi.generate_rekomendasi,
                profile["target"], profile["target_kalori"], tanggal
            ),
            timeout=45,
        )
    except asyncio.TimeoutError:
        await message.reply_text("⏱️ AI-nya lagi lambat, coba lagi beberapa saat lagi ya.")
        return

    if not hasil:
        await message.reply_text("Maaf, gagal nyusun rekomendasi buat sekarang. Coba lagi nanti ya.")
        return

    hasil["_target"] = profile["target"]  # ditandai buat validasi cache berikutnya
    db.save_recommendation(telegram_id, tanggal, hasil)
    await message.reply_text(build_pesan_rekomendasi(hasil, profile))


async def rekomendasi_makanan(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await kirim_rekomendasi(update.effective_user.id, update.message, context)


async def update_berat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_id = update.effective_user.id
    profile = db.get_user_profile(telegram_id)

    if not profile:
        await update.message.reply_text("Kamu belum setup profil. Ketik /profil dulu ya.")
        return

    if not context.args:
        await update.message.reply_text("Format: /berat 69.5")
        return

    try:
        berat_baru = float(context.args[0].replace(",", "."))
    except ValueError:
        await update.message.reply_text("Masukkan angka yang valid ya, contoh: /berat 69.5")
        return

    db.add_weight_log(telegram_id, berat_baru)

    # Update TDEE berdasarkan berat baru
    tdee = calorie_calc.hitung_tdee(berat_baru, profile["tinggi_cm"], profile["umur"], profile["gender"], profile["aktivitas"])
    target_kalori = calorie_calc.hitung_target_kalori(tdee, profile["target"])
    db.save_user_profile(
        telegram_id, berat_baru, profile["tinggi_cm"], profile["umur"],
        profile["gender"], profile["aktivitas"], profile["target"], tdee, target_kalori,
        target_berat_kg=profile.get("target_berat_kg")
    )

    await update.message.reply_text(
        f"Berat badan diupdate: {berat_baru} kg ✅\n"
        f"TDEE & target kalori juga sudah disesuaikan.\n"
        f"🎯 Target kalori harian baru: {target_kalori:.0f} kkal"
    )


def build_pesan_riwayat(telegram_id):
    history = db.get_weight_history(telegram_id, limit=10)
    if not history:
        return "Belum ada riwayat berat badan."

    pesan = "📈 Riwayat berat badan (terbaru dulu):\n\n"
    for h in history:
        pesan += f"• {h['tanggal']}: {h['berat_kg']} kg\n"
    return pesan


async def riwayat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(build_pesan_riwayat(update.effective_user.id))


async def reset_hari_ini(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_id = update.effective_user.id
    db.delete_today_logs(telegram_id)
    await update.message.reply_text("🗑️ Semua log makanan hari ini sudah dihapus. Total kalori hari ini reset ke 0.")


async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    pesan = (
        "🍽️ *Menu Bot Kalori*\n\n"
        "Ini semua yang bisa aku bantu:\n\n"
        "📸 *Kirim foto makanan* — langsung dihitungin kalori & makronya\n"
        "📋 *Setup Profil* — isi data diri buat hitung TDEE & target kalori\n"
        "👤 *Lihat Profil* — cek data & target kamu saat ini\n"
        "📊 *Kalori Hari Ini* — rekap makanan & sisa kalori hari ini\n"
        "🍽️ *Rekomendasi Menu* — menu makan hari ini sesuai target kamu (beda tiap hari)\n"
        "📈 *Riwayat Berat* — pantau progress berat badan\n"
        "🗑️ *Reset Hari Ini* — hapus log makanan hari ini\n\n"
        "Plus otomatis: reminder tiap jam 20:00 WIB kalau kalori udah/belum tercukupi.\n\n"
        "Tap tombol di bawah buat langsung coba 👇"
    )

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("📋 Setup / Update Profil", callback_data="menu:profil")],
        [InlineKeyboardButton("👤 Lihat Profil", callback_data="menu:lihatprofil")],
        [InlineKeyboardButton("📊 Kalori Hari Ini", callback_data="menu:hariini")],
        [InlineKeyboardButton("🍽️ Rekomendasi Menu", callback_data="menu:rekomendasi")],
        [InlineKeyboardButton("📈 Riwayat Berat", callback_data="menu:riwayat")],
        [InlineKeyboardButton("🗑️ Reset Hari Ini", callback_data="menu:reset")],
        [InlineKeyboardButton("❓ Bantuan Lengkap", callback_data="menu:help")],
    ])

    await update.message.reply_text(pesan, reply_markup=keyboard, parse_mode="Markdown")


async def menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    action = query.data.split(":")[1]
    telegram_id = update.effective_user.id

    if action == "profil":
        await query.message.reply_text(
            "Ketik /profil buat mulai setup atau update profil kamu (berat, tinggi, umur, dll)."
        )
    elif action == "lihatprofil":
        await query.message.reply_text(build_pesan_profil(telegram_id))
    elif action == "hariini":
        await query.message.reply_text(build_pesan_hari_ini(telegram_id))
    elif action == "riwayat":
        await query.message.reply_text(build_pesan_riwayat(telegram_id))
    elif action == "rekomendasi":
        await kirim_rekomendasi(telegram_id, query.message, context)
    elif action == "reset":
        db.delete_today_logs(telegram_id)
        await query.message.reply_text("🗑️ Semua log makanan hari ini sudah dihapus. Total kalori hari ini reset ke 0.")
    elif action == "help":
        await query.message.reply_text(TEKS_HELP)


TEKS_HELP = (
    "📖 Daftar perintah:\n\n"
    "/menu - Tampilkan menu interaktif dengan tombol\n"
    "/profil - Setup atau update profil\n"
    "/lihatprofil - Lihat data profil & target kalori kamu saat ini\n"
    "/hariini - Lihat total kalori hari ini\n"
    "/rekomendasi - Rekomendasi menu makan hari ini sesuai target kamu\n"
    "/berat <angka> - Update berat badan, contoh: /berat 69.5\n"
    "/riwayat - Lihat riwayat berat badan\n"
    "/resethariini - Hapus semua log makanan hari ini (buat reset kalau lagi testing)\n\n"
    "Kirim foto makanan kapan aja buat langsung dihitung kalorinya!\n"
    "Kalau bot salah kenalin makanan, klik tombol 🔧 Koreksi manual di bawah hasilnya, "
    "terus tinggal jelasin makanannya pakai kata-kata biasa — ga perlu tau angka gizinya, biar AI yang hitungin."
)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(TEKS_HELP)


# ===================== REMINDER HARIAN =====================

async def cek_reminder_harian(context: ContextTypes.DEFAULT_TYPE):
    """Dijalankan otomatis tiap hari jam 20:00 WIB, cek status kalori tiap user."""
    for telegram_id in db.get_all_users():
        profile = db.get_user_profile(telegram_id)
        if not profile:
            continue

        total = db.get_today_total(telegram_id)
        kalori_total = total["kalori"]
        target_kalori = profile["target_kalori"]
        target = profile["target"]
        sisa = target_kalori - kalori_total

        if target == "defisit":
            if kalori_total >= target_kalori:
                pesan = (
                    f"✅ Mantap! Target kalori defisit hari ini udah tercapai "
                    f"({kalori_total:.0f}/{target_kalori:.0f} kkal).\n"
                    f"Coba hindari ngemil lagi malam ini biar defisitnya konsisten 💪"
                )
            else:
                pesan = (
                    f"📊 Kalori hari ini: {kalori_total:.0f}/{target_kalori:.0f} kkal.\n"
                    f"Masih ada sisa {sisa:.0f} kkal, tapi inget target defisit — jangan kebablasan ya!"
                )
        elif target == "bulking":
            if kalori_total < target_kalori:
                pesan = (
                    f"⚠️ Kalori hari ini baru {kalori_total:.0f}/{target_kalori:.0f} kkal.\n"
                    f"Masih kurang {sisa:.0f} kkal buat capai target bulking hari ini. "
                    f"Yuk tambah cemilan tinggi kalori sebelum tidur! 🍚🥜"
                )
            else:
                pesan = (
                    f"✅ Target kalori bulking hari ini udah tercapai "
                    f"({kalori_total:.0f}/{target_kalori:.0f} kkal). Lanjutkan konsistensinya! 💪"
                )
        else:  # maintenance
            pesan = f"📊 Rekap kalori hari ini: {kalori_total:.0f}/{target_kalori:.0f} kkal."

        try:
            await context.bot.send_message(chat_id=telegram_id, text=pesan)
        except Exception as e:
            logger.warning(f"Gagal kirim reminder ke {telegram_id}: {e}")


async def post_init(app: Application):
    await app.bot.set_my_commands([
        BotCommand("menu", "Tampilkan menu interaktif"),
        BotCommand("mintaakses", "Minta izin akses ke admin (kalau belum bisa pakai bot)"),
        BotCommand("profil", "Setup atau update profil"),
        BotCommand("lihatprofil", "Lihat profil & target kamu"),
        BotCommand("hariini", "Lihat total kalori hari ini"),
        BotCommand("rekomendasi", "Rekomendasi menu makan hari ini"),
        BotCommand("berat", "Update berat badan"),
        BotCommand("riwayat", "Lihat riwayat berat badan"),
        BotCommand("resethariini", "Hapus log makanan hari ini"),
        BotCommand("help", "Bantuan & daftar perintah"),
    ])


def main():
    db.init_db()

    builder = (
        Application.builder()
        .token(TELEGRAM_BOT_TOKEN)
        .post_init(post_init)
        .connect_timeout(60)
        .read_timeout(60)
        .write_timeout(60)
        .pool_timeout(60)
        .get_updates_connect_timeout(60)
        .get_updates_read_timeout(60)
    )

    if TELEGRAM_PROXY:
        builder = builder.proxy(TELEGRAM_PROXY).get_updates_proxy(TELEGRAM_PROXY)
        logger.info(f"Menggunakan proxy: {TELEGRAM_PROXY}")

    app = builder.build()

    profil_conv = ConversationHandler(
        entry_points=[CommandHandler("profil", profil_start)],
        states={
            BERAT: [MessageHandler(filters.TEXT & ~filters.COMMAND, profil_berat)],
            TINGGI: [MessageHandler(filters.TEXT & ~filters.COMMAND, profil_tinggi)],
            UMUR: [MessageHandler(filters.TEXT & ~filters.COMMAND, profil_umur)],
            GENDER: [MessageHandler(filters.TEXT & ~filters.COMMAND, profil_gender)],
            AKTIVITAS: [MessageHandler(filters.TEXT & ~filters.COMMAND, profil_aktivitas)],
            TARGET: [MessageHandler(filters.TEXT & ~filters.COMMAND, profil_target)],
            TARGET_BERAT: [MessageHandler(filters.TEXT & ~filters.COMMAND, profil_target_berat)],
        },
        fallbacks=[CommandHandler("batal", profil_cancel)],
    )

    # Restriksi akses dicek PALING AWAL, sebelum handler lain diproses
    app.add_handler(TypeHandler(Update, cek_akses), group=-1)

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("menu", menu))
    app.add_handler(CommandHandler("mintaakses", minta_akses))
    app.add_handler(CallbackQueryHandler(akses_callback, pattern=r"^akses_(izinkan|tolak):"))
    app.add_handler(profil_conv)
    app.add_handler(CommandHandler("lihatprofil", lihat_profil))
    app.add_handler(CommandHandler("hariini", hari_ini))
    app.add_handler(CommandHandler("rekomendasi", rekomendasi_makanan))
    app.add_handler(CommandHandler("berat", update_berat))
    app.add_handler(CommandHandler("riwayat", riwayat))
    app.add_handler(CommandHandler("resethariini", reset_hari_ini))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(CallbackQueryHandler(koreksi_callback, pattern=r"^koreksi:"))
    app.add_handler(CallbackQueryHandler(menu_callback, pattern=r"^menu:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    # Reminder harian jam 20:00 WIB — cek status kalori tiap user
    app.job_queue.run_daily(
        cek_reminder_harian,
        time=datetime.time(hour=20, minute=0, tzinfo=ZoneInfo("Asia/Jakarta")),
        name="reminder_harian",
    )

    logger.info("Bot berjalan...")
    app.run_polling()


if __name__ == "__main__":
    main()