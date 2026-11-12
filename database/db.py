import aiosqlite
from config import DATABASE_PATH

async def init_db():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        # Таблица мероприятий (МП)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS events_mp (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                peer_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                nickname TEXT NOT NULL,
                title TEXT NOT NULL,
                event_date TEXT NOT NULL,       -- YYYY-MM-DD
                time_slot TEXT NOT NULL,        -- Например: 18:00 или 'вечер', 'день', 'утро'
                time_category TEXT DEFAULT '',  -- 'утро', 'день', 'вечер'
                status TEXT DEFAULT 'active',   -- 'active', 'cancelled'
                cancel_reason TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Таблица записей/ЧС/напоминаний по дням
        await db.execute("""
            CREATE TABLE IF NOT EXISTS notes_blacklist (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                peer_id INTEGER NOT NULL,
                author_id INTEGER NOT NULL,
                target_user TEXT,               -- Имя / ID / Ник
                note_text TEXT NOT NULL,        -- "Коля был занесен в ЧС"
                start_date TEXT NOT NULL,       -- YYYY-MM-DD
                end_date TEXT,                  -- YYYY-MM-DD (если диапазон)
                is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Таблица настроек чатов (связка бесед, время уведомлений)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS chat_settings (
                peer_id INTEGER PRIMARY KEY,
                spreadsheet_id TEXT,
                morning_notify_time TEXT DEFAULT '09:00',
                evening_notify_time TEXT DEFAULT '21:00',
                is_active INTEGER DEFAULT 1
            )
        """)

        await db.commit()

def get_db():
    return aiosqlite.connect(DATABASE_PATH)

