import os
import asyncio
import logging
from typing import Optional, List, Dict, Any
from datetime import datetime

logger = logging.getLogger(__name__)

class GoogleSheetsService:
    def __init__(self, credentials_path: str, spreadsheet_id: str):
        self.credentials_path = credentials_path
        self.spreadsheet_id = spreadsheet_id
        self.client = None
        self._enabled = False

    def init_service(self):
        """Синхронная или фоновая инициализация подключения к Google Sheets"""
        if not os.path.exists(self.credentials_path):
            logger.warning(f"Файл ключа Google {self.credentials_path} не найден. Работаем в локальном режиме.")
            return False

        if not self.spreadsheet_id:
            logger.warning("GOOGLE_SPREADSHEET_ID не указан в .env. Работаем в локальном режиме.")
            return False

        try:
            import gspread
            from google.oauth2.service_account import Credentials

            scopes = [
                "https://www.googleapis.com/auth/spreadsheets",
                "https://www.googleapis.com/auth/drive"
            ]
            creds = Credentials.from_service_account_file(self.credentials_path, scopes=scopes)
            self.client = gspread.authorize(creds)
            self._enabled = True
            logger.info("Успешное подключение к Google Sheets API!")
            self._ensure_sheets_exist()
            return True
        except Exception as e:
            logger.error(f"Ошибка при инициализации Google Sheets: {e}")
            self._enabled = False
            return False

    def _ensure_sheets_exist(self):
        """Проверяет и создает необходимые листы с заголовками"""
        if not self._enabled or not self.client:
            return

        try:
            sheet = self.client.open_by_key(self.spreadsheet_id)
            worksheets = [ws.title for ws in sheet.worksheets()]

            # 1. Лист 'Мероприятия'
            if "Мероприятия" not in worksheets:
                ws_mp = sheet.add_worksheet(title="Мероприятия", rows="500", cols="10")
                ws_mp.append_row([
                    "ID", "Дата проведения", "Время", "Категория", 
                    "Никнейм", "Название МП", "Статус", "Причина отката", "Дата записи"
                ])

            # 2. Лист 'ЧС и Заметки'
            if "ЧС и Заметки" not in worksheets:
                ws_notes = sheet.add_worksheet(title="ЧС и Заметки", rows="500", cols="8")
                ws_notes.append_row([
                    "ID", "Пользователь/Ник", "Информация / Заметка", 
                    "Дата с", "Дата по", "Статус", "Дата создания"
                ])
        except Exception as e:
            logger.error(f"Ошибка проверки структуры листов Google Таблицы: {e}")

    async def append_event_mp(
        self,
        event_id: int,
        event_date: str,
        time_slot: str,
        time_category: str,
        nickname: str,
        title: str
    ):
        """Добавляет строку МП в Google Таблицу (в отдельном потоке)"""
        if not self._enabled:
            return

        def _sync_append():
            try:
                sheet = self.client.open_by_key(self.spreadsheet_id)
                ws = sheet.worksheet("Мероприятия")
                ws.append_row([
                    event_id,
                    event_date,
                    time_slot,
                    time_category,
                    nickname,
                    title,
                    "Активно",
                    "",
                    datetime.now().strftime("%d.%m.%Y %H:%M")
                ])
            except Exception as e:
                logger.error(f"Ошибка записи МП в Google Таблицу: {e}")

        await asyncio.to_thread(_sync_append)

    async def update_event_status_cancelled(self, event_id: int, reason: str):
        """Отмечает мероприятие как отмененное в Google Таблице"""
        if not self._enabled:
            return

        def _sync_cancel():
            try:
                sheet = self.client.open_by_key(self.spreadsheet_id)
                ws = sheet.worksheet("Мероприятия")
                # Ищем по первому столбцу (ID)
                cell = ws.find(str(event_id))
                if cell and cell.col == 1:
                    row = cell.row
                    ws.update_cell(row, 7, "Откат")
                    ws.update_cell(row, 8, reason)
            except Exception as e:
                logger.error(f"Ошибка обновления отката МП в Google Таблице: {e}")

        await asyncio.to_thread(_sync_cancel)

    async def append_note(
        self,
        note_id: int,
        target_user: str,
        note_text: str,
        start_date: str,
        end_date: Optional[str]
    ):
        """Добавляет строку ЧС / Заметки в Google Таблицу"""
        if not self._enabled:
            return

        def _sync_append_note():
            try:
                sheet = self.client.open_by_key(self.spreadsheet_id)
                ws = sheet.worksheet("ЧС и Заметки")
                ws.append_row([
                    note_id,
                    target_user,
                    note_text,
                    start_date,
                    end_date or "Бессрочно",
                    "Активен",
                    datetime.now().strftime("%d.%m.%Y %H:%M")
                ])
            except Exception as e:
                logger.error(f"Ошибка записи заметки в Google Таблицу: {e}")

        await asyncio.to_thread(_sync_append_note)

    async def clear_sheets(self):
        """Очистка строк с сохранением шапки таблицы"""
        if not self._enabled:
            return

        def _sync_clear():
            try:
                sheet = self.client.open_by_key(self.spreadsheet_id)
                for sheet_name, header in [
                    ("Мероприятия", ["ID", "Дата проведения", "Время", "Категория", "Никнейм", "Название МП", "Статус", "Причина отката", "Дата записи"]),
                    ("ЧС и Заметки", ["ID", "Пользователь/Ник", "Информация / Заметка", "Дата с", "Дата по", "Статус", "Дата создания"])
                ]:
                    try:
                        ws = sheet.worksheet(sheet_name)
                        ws.clear()
                        ws.append_row(header)
                    except Exception:
                        pass
            except Exception as e:
                logger.error(f"Ошибка очистки Google Таблицы: {e}")

        await asyncio.to_thread(_sync_clear)
