import sqlite3
import json
from datetime import datetime
from zoneinfo import ZoneInfo
from config import DB_PATH


def tanggal_hari_ini():
    """Tanggal 'hari ini' berdasarkan zona waktu WIB, bukan jam server."""
    return datetime.now(ZoneInfo("Asia/Jakarta")).date().isoformat()


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            telegram_id INTEGER PRIMARY KEY,
            berat_kg REAL,
            tinggi_cm REAL,
            umur INTEGER,
            gender TEXT,              -- 'L' atau 'P'
            aktivitas TEXT,           -- 'sedentary','ringan','sedang','berat','sangat_berat'
            target TEXT,              -- 'defisit','maintenance','bulking'
            tdee REAL,
            target_kalori REAL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS allowed_users (
            telegram_id INTEGER PRIMARY KEY,
            nama TEXT,
            added_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS daily_recommendations (
            telegram_id INTEGER,
            tanggal TEXT,
            data TEXT,
            PRIMARY KEY (telegram_id, tanggal)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS food_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER,
            tanggal TEXT,
            nama_makanan TEXT,
            kalori REAL,
            protein REAL,
            karbo REAL,
            lemak REAL,
            waktu TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (telegram_id) REFERENCES users(telegram_id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS weight_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER,
            tanggal TEXT,
            berat_kg REAL,
            FOREIGN KEY (telegram_id) REFERENCES users(telegram_id)
        )
    """)

    conn.commit()

    # Migrasi kolom baru buat database lama yang udah pernah dibuat sebelumnya
    try:
        cur.execute("ALTER TABLE users ADD COLUMN target_berat_kg REAL")
        conn.commit()
    except sqlite3.OperationalError:
        pass  # kolom udah ada, lewati

    conn.close()


def save_user_profile(telegram_id, berat_kg, tinggi_cm, umur, gender, aktivitas, target, tdee, target_kalori, target_berat_kg=None):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO users (telegram_id, berat_kg, tinggi_cm, umur, gender, aktivitas, target, tdee, target_kalori, target_berat_kg)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(telegram_id) DO UPDATE SET
            berat_kg=excluded.berat_kg,
            tinggi_cm=excluded.tinggi_cm,
            umur=excluded.umur,
            gender=excluded.gender,
            aktivitas=excluded.aktivitas,
            target=excluded.target,
            tdee=excluded.tdee,
            target_kalori=excluded.target_kalori,
            target_berat_kg=excluded.target_berat_kg
    """, (telegram_id, berat_kg, tinggi_cm, umur, gender, aktivitas, target, tdee, target_kalori, target_berat_kg))
    conn.commit()
    conn.close()


def get_user_profile(telegram_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE telegram_id = ?", (telegram_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def is_user_allowed(telegram_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM allowed_users WHERE telegram_id = ?", (telegram_id,))
    row = cur.fetchone()
    conn.close()
    return row is not None


def add_allowed_user(telegram_id, nama=None):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT OR IGNORE INTO allowed_users (telegram_id, nama) VALUES (?, ?)",
        (telegram_id, nama)
    )
    conn.commit()
    conn.close()


def get_allowed_users():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM allowed_users")
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_all_users():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT telegram_id FROM users")
    rows = cur.fetchall()
    conn.close()
    return [r["telegram_id"] for r in rows]


def add_food_log(telegram_id, nama_makanan, kalori, protein, karbo, lemak):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO food_logs (telegram_id, tanggal, nama_makanan, kalori, protein, karbo, lemak)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (telegram_id, tanggal_hari_ini(), nama_makanan, kalori, protein, karbo, lemak))
    conn.commit()
    log_id = cur.lastrowid
    conn.close()
    return log_id


def update_food_log(log_id, nama_makanan, kalori, protein, karbo, lemak):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        UPDATE food_logs SET nama_makanan=?, kalori=?, protein=?, karbo=?, lemak=?
        WHERE id=?
    """, (nama_makanan, kalori, protein, karbo, lemak, log_id))
    conn.commit()
    conn.close()


def get_today_logs(telegram_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT * FROM food_logs WHERE telegram_id = ? AND tanggal = ? ORDER BY waktu ASC
    """, (telegram_id, tanggal_hari_ini()))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_today_total(telegram_id):
    logs = get_today_logs(telegram_id)
    total = {"kalori": 0, "protein": 0, "karbo": 0, "lemak": 0}
    for log in logs:
        total["kalori"] += log["kalori"] or 0
        total["protein"] += log["protein"] or 0
        total["karbo"] += log["karbo"] or 0
        total["lemak"] += log["lemak"] or 0
    return total


def add_weight_log(telegram_id, berat_kg):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO weight_logs (telegram_id, tanggal, berat_kg) VALUES (?, ?, ?)
    """, (telegram_id, tanggal_hari_ini(), berat_kg))
    conn.commit()
    conn.close()


def get_weight_history(telegram_id, limit=7):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT * FROM weight_logs WHERE telegram_id = ? ORDER BY tanggal DESC LIMIT ?
    """, (telegram_id, limit))
    rows = cur.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def delete_today_logs(telegram_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        DELETE FROM food_logs WHERE telegram_id = ? AND tanggal = ?
    """, (telegram_id, tanggal_hari_ini()))
    conn.commit()
    conn.close()


def get_cached_recommendation(telegram_id, tanggal):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "SELECT data FROM daily_recommendations WHERE telegram_id = ? AND tanggal = ?",
        (telegram_id, tanggal)
    )
    row = cur.fetchone()
    conn.close()
    if row:
        return json.loads(row["data"])
    return None


def save_recommendation(telegram_id, tanggal, data_dict):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO daily_recommendations (telegram_id, tanggal, data)
        VALUES (?, ?, ?)
        ON CONFLICT(telegram_id, tanggal) DO UPDATE SET data=excluded.data
    """, (telegram_id, tanggal, json.dumps(data_dict)))
    conn.commit()
    conn.close()