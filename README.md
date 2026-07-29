# Bot Kalori Telegram

Bot Telegram yang bisa menghitung kalori dari foto makanan, menghitung kebutuhan kalori harian (TDEE), dan membantu proses defisit kalori.

## Fitur

- `/profil` — setup data diri (berat, tinggi, umur, gender, aktivitas, target, target berat badan) → otomatis hitung TDEE, target kalori harian, dan estimasi waktu capai target berat
- `/lihatprofil` — lihat data profil dan target yang udah tersimpan tanpa perlu isi ulang
- Kirim foto makanan → bot analisis pakai AI dan balas estimasi kalori + makro (protein/karbo/lemak)
- **Koreksi manual** — kalau bot salah kenalin makanan, klik tombol "🔧 Salah? Koreksi manual" di bawah hasil analisis, lalu ketik data yang benar
- **Reminder otomatis jam 20:00 WIB** — cek status kalori harian: kalau target defisit sudah tercapai, diingatkan biar ga ngemil lagi; kalau target bulking masih kurang, diingatkan buat nambah cemilan
- **Akses private** — bot bisa dibatasi cuma buat Telegram ID tertentu (lihat bagian setup di bawah)
- `/hariini` — lihat rekap kalori yang sudah dimakan hari ini vs target
- `/berat <angka>` — update berat badan, otomatis re-hitung TDEE
- `/riwayat` — lihat riwayat berat badan
- `/resethariini` — hapus semua log makanan hari ini (buat testing)
- `/help` — daftar perintah

## Cara Membatasi Akses Bot (Penting buat Privasi)

Ada dua cara. **Cara pertama** (direkomendasikan) — akses dikelola langsung dari Telegram, ga perlu edit `.env` tiap ada yang mau pakai:

1. Chat bot **@userinfobot** di Telegram buat dapetin Telegram ID kamu sendiri
2. Isi di `.env`:
   ```
   ADMIN_USER_ID=id_telegram_kamu
   ```
3. Restart bot sekali aja
4. Sekarang kalau ada temen yang mau pakai bot, mereka tinggal chat bot dan ketik **`/mintaakses`**
5. Kamu (sebagai admin) otomatis dapat notifikasi lengkap dengan tombol **✅ Izinkan** / **❌ Tolak**
6. Tap tombolnya — orangnya langsung bisa akses, ga perlu edit kode atau restart bot sama sekali

**Cara kedua** (lama, statis) — isi langsung daftar ID yang diizinkan di `.env`, cocok kalau daftarnya udah fix dari awal dan ga akan nambah:
```
ALLOWED_USER_IDS=123456789,987654321
```
Kalau pakai cara ini, tiap nambah orang baru tetap harus edit `.env` dan restart bot.

Dua cara ini bisa dipakai barengan — `ADMIN_USER_ID` buat approval dinamis, `ALLOWED_USER_IDS` buat orang yang emang udah pasti dari awal (misal kamu sendiri).

## Cara Install & Jalankan (Laragon / lokal)

### 1. Install Python

Pastikan Python 3.10+ sudah terinstall. Cek dengan:
```
python --version
```

### 2. Install dependency

Buka terminal di folder `kalori-bot`, jalankan:
```
pip install -r requirements.txt
```

### 3. Isi credential

1. Copy file `.env.example` jadi `.env`
2. Buka `.env`, isi dengan token dan API key kamu:
```
TELEGRAM_BOT_TOKEN=token_dari_botfather
GEMINI_API_KEY=api_key_dari_google_ai_studio
```

### 4. Jalankan bot

```
python bot.py
```

Kalau muncul log `Bot berjalan...` artinya bot sudah aktif. Buka Telegram, cari bot kamu, ketik `/start`.

## Alur Pemakaian

1. User ketik `/profil` → isi berat, tinggi, umur, gender, level aktivitas, dan tujuan (defisit/maintenance/bulking)
2. Bot otomatis hitung TDEE (kebutuhan kalori harian) dan target kalori sesuai tujuan
3. User kirim foto makanan kapan saja → bot kirim ke Gemini Vision → dapat estimasi kalori & makro → tersimpan otomatis
4. User bisa cek `/hariini` untuk lihat total kalori hari itu vs target
5. User update `/berat <angka>` secara berkala untuk pantau progress dan re-kalkulasi TDEE

## Struktur File

```
kalori-bot/
├── bot.py              # Entry point, semua command & handler Telegram
├── db.py               # Database SQLite (users, food_logs, weight_logs)
├── calorie_calc.py     # Rumus TDEE (Mifflin-St Jeor) dan kalkulasi defisit
├── vision.py           # Integrasi Gemini Vision untuk analisis foto makanan
├── config.py           # Load environment variable
├── requirements.txt    # Daftar dependency Python
└── .env.example        # Template environment variable
```

## Catatan Penting

- Estimasi kalori dari foto adalah **estimasi AI**, bukan nilai lab yang presisi 100%. Cukup akurat untuk tracking harian, tapi bisa meleset terutama untuk makanan campuran atau porsi yang tidak biasa.
- Database SQLite (`kalori_bot.db`) akan otomatis dibuat saat bot pertama kali dijalankan — tidak perlu setup database terpisah.
- Bot ini pakai `run_polling()` — cocok untuk development/personal use. Kalau nanti mau deploy ke server 24/7, bisa dipertimbangkan pakai webhook + hosting (VPS, Railway, dll) — kita bahas nanti kalau sudah sampai tahap itu.

## Cara Deploy 24 Jam (Railway)

Supaya bot jalan terus tanpa laptop nyala. Railway paling gampang buat pemula, ada free trial credit di awal.

### 1. Push project ke GitHub

1. Buat repo baru di GitHub (bisa private)
2. Upload semua file project ini ke repo tersebut
3. **PENTING**: jangan upload file `.env` (isi token asli) ke GitHub — cukup `.env.example` aja. Bikin file `.gitignore` isinya:
   ```
   .env
   kalori_bot.db
   __pycache__/
   ```

### 2. Deploy ke Railway

1. Buka https://railway.app, daftar/login (bisa pakai akun GitHub)
2. Klik **"New Project"** → **"Deploy from GitHub repo"**
3. Pilih repo bot kalori yang tadi di-push
4. Railway otomatis detect `Procfile` dan `requirements.txt`, langsung mulai build

### 3. Isi Environment Variables

1. Di dashboard project Railway, buka tab **"Variables"**
2. Tambahkan:
   ```
   TELEGRAM_BOT_TOKEN = token_dari_botfather
   GEMINI_API_KEY = api_key_gemini
   ```
3. Railway otomatis redeploy setelah variable ditambahkan

### 4. Cek status jalan

1. Buka tab **"Deployments"** → klik deployment yang aktif → lihat **"View Logs"**
2. Harus muncul log `Bot berjalan...` tanpa error
3. Test di Telegram, kirim `/start`

### ⚠️ Catatan Penting soal Database

Database SQLite (`kalori_bot.db`) tersimpan di dalam container Railway. Kalau container di-redeploy/restart, **data bisa hilang** karena filesystem-nya ephemeral secara default.

Biar data aman, tambahkan **Volume** di Railway:
1. Di project Railway, klik tab **"Settings"** → **"Volumes"**
2. Klik **"New Volume"**, mount path: `/app/data`
3. Update `config.py` biar `DB_PATH` nunjuk ke `/app/data/kalori_bot.db` waktu di production

Kalau lu belum terlalu concern soal data hilang pas awal-awal testing, langkah ini bisa nyusul belakangan — yang penting bot-nya jalan dulu.

## Rencana Pengembangan Selanjutnya

- [ ] Grafik progress berat badan mingguan
- [x] Reminder otomatis kalau kalori sudah/belum tercukupi
- [x] Koreksi manual kalau bot salah kenalin makanan
- [x] Restriksi akses bot (privasi)
- [x] Lihat profil tanpa isi ulang
- [x] Target berat badan & estimasi waktu capai
- [ ] Volume persisten di Railway biar data ga hilang saat redeploy
- [ ] Handle foto yang dikirim sebagai file/dokumen (bukan foto biasa)
- [ ] Ekspansi ke WhatsApp
