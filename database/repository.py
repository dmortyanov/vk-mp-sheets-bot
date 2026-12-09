from typing import List, Dict, Any, Optional
from datetime import datetime, date
from database.db import get_db

class Repository:
    # --- МЕРОПРИЯТИЯ (МП) ---

    @staticmethod
    async def add_event_mp(
        peer_id: int,
        user_id: int,
        nickname: str,
        title: str,
        event_date: str,
        time_slot: str,
        time_category: str = ""
    ) -> int:
        """Добавляет занятие МП"""
        async with get_db() as db:
            cursor = await db.execute(
                """
                INSERT INTO events_mp (peer_id, user_id, nickname, title, event_date, time_slot, time_category, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'active')
                """,
                (peer_id, user_id, nickname, title, event_date, time_slot, time_category)
            )
            await db.commit()
            return cursor.lastrowid

    @staticmethod
    async def get_events_for_date(peer_id: int, event_date: str, only_active: bool = True) -> List[Dict[str, Any]]:
        """Получает список МП на конкретную дату"""
        async with get_db() as db:
            db.row_factory = lambda c, r: dict(zip([col[0] for col in c.description], r))
            query = "SELECT * FROM events_mp WHERE peer_id = ? AND event_date = ?"
            params = [peer_id, event_date]
            if only_active:
                query += " AND status = 'active'"
            query += " ORDER BY time_slot ASC, id ASC"

            async with db.execute(query, params) as cursor:
                return await cursor.fetchall()

    @staticmethod
    async def cancel_event_mp(
        peer_id: int,
        nickname: str,
        title: str,
        time_slot: str,
        reason: str
    ) -> Optional[int]:
        """Откат МП по нику, названию и времени"""
        async with get_db() as db:
            # Ищем активное МП
            async with db.execute(
                """
                SELECT id FROM events_mp 
                WHERE peer_id = ? AND LOWER(nickname) = LOWER(?) AND LOWER(title) = LOWER(?) AND status = 'active'
                ORDER BY id DESC LIMIT 1
                """,
                (peer_id, nickname.strip(), title.strip())
            ) as cursor:
                row = await cursor.fetchone()
                if not row:
                    return None
                event_id = row[0]

            await db.execute(
                """
                UPDATE events_mp 
                SET status = 'cancelled', cancel_reason = ?
                WHERE id = ?
                """,
                (reason.strip(), event_id)
            )
            await db.commit()
            return event_id

    @staticmethod
    async def find_active_event(peer_id: int, event_date: str, title: str, time_slot: str) -> Optional[Dict[str, Any]]:
        """Ищет активное МП по дате, названию (#id Название) и времени"""
        async with get_db() as db:
            db.row_factory = lambda c, r: dict(zip([col[0] for col in c.description], r))
            async with db.execute(
                """
                SELECT * FROM events_mp
                WHERE peer_id = ? AND event_date = ? AND LOWER(title) = LOWER(?)
                  AND REPLACE(time_slot, ' ', '') = REPLACE(?, ' ', '') AND status = 'active'
                ORDER BY id DESC LIMIT 1
                """,
                (peer_id, event_date, title.strip(), time_slot.strip())
            ) as cursor:
                return await cursor.fetchone()

    @staticmethod
    async def update_event_nickname(event_id: int, nickname: str):
        async with get_db() as db:
            await db.execute("UPDATE events_mp SET nickname = ? WHERE id = ?", (nickname, event_id))
            await db.commit()

    @staticmethod
    async def update_event_time(event_id: int, new_time_slot: str, new_category: str = "") -> bool:
        """Обновляет время проведения МП"""
        async with get_db() as db:
            await db.execute(
                "UPDATE events_mp SET time_slot = ?, time_category = ? WHERE id = ?",
                (new_time_slot, new_category, event_id)
            )
            await db.commit()
            return True

    @staticmethod
    async def get_event_by_id(event_id: int) -> Optional[Dict[str, Any]]:
        async with get_db() as db:
            db.row_factory = lambda c, r: dict(zip([col[0] for col in c.description], r))
            async with db.execute("SELECT * FROM events_mp WHERE id = ?", (event_id,)) as cursor:
                return await cursor.fetchone()

    @staticmethod
    async def clear_all_events(peer_id: int) -> int:
        """Полная очистка данных МП в беседе"""
        async with get_db() as db:
            cursor = await db.execute("DELETE FROM events_mp WHERE peer_id = ?", (peer_id,))
            await db.commit()
            return cursor.rowcount

    # --- ЗАМЕТКИ / ЧС / НАПОМИНАНИЯ ---

    @staticmethod
    async def add_note_blacklist(
        peer_id: int,
        author_id: int,
        target_user: str,
        note_text: str,
        start_date: str,
        end_date: Optional[str] = None
    ) -> int:
        """Добавляет информацию (например, занесение в ЧС с X по Y число)"""
        async with get_db() as db:
            cursor = await db.execute(
                """
                INSERT INTO notes_blacklist (peer_id, author_id, target_user, note_text, start_date, end_date)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (peer_id, author_id, target_user, note_text, start_date, end_date)
            )
            await db.commit()
            return cursor.lastrowid

    @staticmethod
    async def get_notes_for_date(peer_id: int, target_date: str) -> List[Dict[str, Any]]:
        """Получает заметки и записи ЧС, активные на указанную дату"""
        async with get_db() as db:
            db.row_factory = lambda c, r: dict(zip([col[0] for col in c.description], r))
            async with db.execute(
                """
                SELECT * FROM notes_blacklist
                WHERE peer_id = ? AND is_active = 1
                  AND start_date <= ? AND (end_date IS NULL OR end_date >= ?)
                ORDER BY id ASC
                """,
                (peer_id, target_date, target_date)
            ) as cursor:
                return await cursor.fetchall()

    @staticmethod
    async def clear_all_notes(peer_id: int) -> int:
        """Очистка всех заметок / ЧС в беседе"""
        async with get_db() as db:
            cursor = await db.execute("DELETE FROM notes_blacklist WHERE peer_id = ?", (peer_id,))
            await db.commit()
            return cursor.rowcount

    # --- НАСТРОЙКИ ЧАТОВ ---

    @staticmethod
    async def get_all_active_chats() -> List[int]:
        """Возвращает список всех активных бесед для планировщика"""
        async with get_db() as db:
            async with db.execute("SELECT DISTINCT peer_id FROM events_mp UNION SELECT peer_id FROM chat_settings") as cursor:
                rows = await cursor.fetchall()
                return [r[0] for r in rows if r[0] > 0]

