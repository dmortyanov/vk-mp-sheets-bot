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
        """Проверяет, создает необходимые листы и применяет стильное оформление"""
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
            else:
                ws_mp = sheet.worksheet("Мероприятия")

            # 2. Лист 'ЧС и Заметки'
            if "ЧС и Заметки" not in worksheets:
                ws_notes = sheet.add_worksheet(title="ЧС и Заметки", rows="500", cols="8")
                ws_notes.append_row([
                    "ID", "Пользователь/Ник", "Информация / Заметка", 
                    "Дата с", "Дата по", "Статус", "Дата создания"
                ])
            else:
                ws_notes = sheet.worksheet("ЧС и Заметки")

            # Применяем красивый дизайн к обоим листам
            self._apply_styling(sheet, ws_mp, ws_notes)

        except Exception as e:
            logger.error(f"Ошибка проверки структуры листов Google Таблицы: {e}")

    def _apply_styling(self, sheet, ws_mp, ws_notes):
        """Настраивает цвета, шрифты, ширину колонок и закрепление строк"""
        try:
            # Стилизуем лист «Мероприятия»
            self._style_worksheet(
                ws_mp,
                header_bg={"red": 0.11, "green": 0.27, "blue": 0.53},  # Глубокий синий #1B4587
                column_widths={"A": 60, "B": 130, "C": 90, "D": 110, "E": 140, "F": 220, "G": 110, "H": 220, "I": 140}
            )

            # Стилизуем лист «ЧС и Заметки»
            self._style_worksheet(
                ws_notes,
                header_bg={"red": 0.45, "green": 0.15, "blue": 0.18},  # Бордовый #73262E
                column_widths={"A": 60, "B": 160, "C": 260, "D": 120, "E": 120, "F": 110, "G": 140}
            )
            logger.info("🎨 Дизайн и форматирование Google Таблицы успешно применены!")
        except Exception as e:
            logger.warning(f"Не удалось применить полное оформление таблицы: {e}")

    def _style_worksheet(self, ws, header_bg: dict, column_widths: dict):
        """Форматирует шапку, закрепляет строку и выравнивает текст"""
        try:
            # Закрепляем 1-ю строку (шапку)
            ws.freeze(rows=1)

            # Форматируем шапку: цвет фона, белый жирный текст, выравнивание по центру
            ws.format("A1:Z1", {
                "backgroundColor": header_bg,
                "horizontalAlignment": "CENTER",
                "verticalAlignment": "MIDDLE",
                "textFormat": {
                    "foregroundColor": {"red": 1.0, "green": 1.0, "blue": 1.0},
                    "fontSize": 11,
                    "bold": True
                }
            })

            # Форматируем остальные строки (A2:Z500): вертикальное выравнивание по центру, размер 10
            ws.format("A2:Z500", {
                "verticalAlignment": "MIDDLE",
                "textFormat": {
                    "fontSize": 10
                }
            })

            # Центрируем ключевые колонки (ID, Даты, Время, Статусы)
            ws.format("A2:D500", {"horizontalAlignment": "CENTER"})
            ws.format("G2:G500", {"horizontalAlignment": "CENTER"})

            # Задаем ширину колонок
            for col_letter, width in column_widths.items():
                try:
                    # Преобразуем букву в индекс 1..N
                    col_idx = ord(col_letter.upper()) - ord('A') + 1
                    ws.columns_auto_resize(col_idx - 1, col_idx)
                except Exception:
                    pass
        except Exception as err:
            logger.warning(f"Ошибка при стилизации листа {ws.title}: {err}")

    async def append_event_mp(
        self,
        event_id: int,
        event_date: str,
        time_slot: str,
        time_category: str,
        nickname: str,
        title: str
    ):
        """Добавляет строку МП в Google Таблицу и оформляет ячейку статуса"""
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
                # Оформляем статус "Активно" мягким зеленым бейджем
                last_row = len(ws.col_values(1))
                ws.format(f"G{last_row}", {
                    "backgroundColor": {"red": 0.85, "green": 0.94, "blue": 0.85},
                    "horizontalAlignment": "CENTER",
                    "textFormat": {"foregroundColor": {"red": 0.08, "green": 0.45, "blue": 0.15}, "bold": True}
                })
            except Exception as e:
                logger.error(f"Ошибка записи МП в Google Таблицу: {e}")

        await asyncio.to_thread(_sync_append)

    async def update_event_status_cancelled(self, event_id: int, reason: str):
        """Отмечает мероприятие как отмененное с красным бейджем"""
        if not self._enabled:
            return

        def _sync_cancel():
            try:
                sheet = self.client.open_by_key(self.spreadsheet_id)
                ws = sheet.worksheet("Мероприятия")
                cell = ws.find(str(event_id))
                if cell and cell.col == 1:
                    row = cell.row
                    ws.update_cell(row, 7, "Откат")
                    ws.update_cell(row, 8, reason)
                    # Оформляем статус "Откат" мягким красным бейджем
                    ws.format(f"G{row}", {
                        "backgroundColor": {"red": 0.98, "green": 0.84, "blue": 0.85},
                        "horizontalAlignment": "CENTER",
                        "textFormat": {"foregroundColor": {"red": 0.65, "green": 0.12, "blue": 0.15}, "bold": True}
                    })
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
        """Добавляет строку ЧС / Заметки в Google Таблицу со стилизацией"""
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
                    "В ЧС",
                    datetime.now().strftime("%d.%m.%Y %H:%M")
                ])
                last_row = len(ws.col_values(1))
                ws.format(f"F{last_row}", {
                    "backgroundColor": {"red": 0.98, "green": 0.84, "blue": 0.85},
                    "horizontalAlignment": "CENTER",
                    "textFormat": {"foregroundColor": {"red": 0.65, "green": 0.12, "blue": 0.15}, "bold": True}
                })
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


# Глобальный экземпляр
_sheets_instance: Optional[GoogleSheetsService] = None

def init_sheets_service(credentials_path: str, spreadsheet_id: str) -> GoogleSheetsService:
    global _sheets_instance
    _sheets_instance = GoogleSheetsService(credentials_path, spreadsheet_id)
    _sheets_instance.init_service()
    return _sheets_instance

def get_sheets_service() -> Optional[GoogleSheetsService]:
    return _sheets_instance


