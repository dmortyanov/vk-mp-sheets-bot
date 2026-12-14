import os
import re
import asyncio
import logging
from typing import Optional
from datetime import datetime

from database.mp_catalog import MP_CATALOG_FULL

logger = logging.getLogger(__name__)

CATALOG_SHEET = "Справочник МП"

# Колонки листа дня (как в «Проведение Мп.xlsx» + колонка проводящего для /замена)
HEADERS = [
    "Номер МП", "ID МП", "Название МП", "Ссылка", "Время проведения",
    "Точка телепорта (Факт)", "Точка телепорта (План)", "Призовой фонд", "Проводящий (Ник)",
    "Проблемы после занятия",
]
COL_WIDTHS = [110, 70, 240, 180, 150, 210, 210, 140, 170, 220]
FIRST_DATA_ROW = 4
PREFILL_ROWS = 30  # сколько строк размечаем заранее

WEEKDAYS = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]

C_GREY = {"red": 0.937, "green": 0.937, "blue": 0.937}     # #EFEFEF
C_YELLOW = {"red": 0.969, "green": 0.796, "blue": 0.302}   # #F7CB4D
C_WHITE = {"red": 1, "green": 1, "blue": 1}
C_CREAM = {"red": 0.996, "green": 0.973, "blue": 0.890}    # #FEF8E3
C_BORDER = {"red": 0.6, "green": 0.6, "blue": 0.6}

DATE_SHEET_RE = re.compile(r"^\d{2}\.\d{2}\.\d{4}$")


# Разделитель аргументов формул зависит от локали таблицы (ru_RU -> ";")
SEP = ","


def _row_formulas(r: int) -> dict:
    """Формулы строки r (как в шаблоне клиента: подтягиваем данные из справочника по ID)"""
    s = SEP
    look = lambda col: f"=IFERROR(VLOOKUP(B{r}{s}'{CATALOG_SHEET}'!A:D{s}{col}{s}FALSE){s}\"\")"
    return {
        "A": f'=IF(ISNUMBER(B{r}){s}ROW()-{FIRST_DATA_ROW - 1}{s}"")',
        "C": look(2),
        "G": look(3),
        "H": look(4),
    }


def _sheet_title(event_date: str) -> str:
    """YYYY-MM-DD -> DD.MM.YYYY"""
    return datetime.strptime(event_date, "%Y-%m-%d").strftime("%d.%m.%Y")


def _time_sort_key(time_str: str) -> tuple:
    """Ключ сортировки времени: сначала ЧЧ:ММ по возрастанию, затем словесные слоты"""
    s = str(time_str or "").strip().lower()
    m = re.match(r"^(\d{1,2})[:.\-](\d{2})$", s)
    if m:
        return (0, int(m.group(1)) * 60 + int(m.group(2)), s)
    if "утр" in s:
        return (0, 10 * 60, s)
    if "ден" in s or "днем" in s:
        return (0, 15 * 60, s)
    if "вечер" in s:
        return (0, 19 * 60, s)
    if "ноч" in s:
        return (0, 22 * 60, s)
    return (1, 9999, s)


class GoogleSheetsService:
    def __init__(self, credentials_path: str, spreadsheet_id: str):
        self.credentials_path = credentials_path
        self.spreadsheet_id = spreadsheet_id
        self.client = None
        self._enabled = False
        self._lock = asyncio.Lock()

    # ---------- инициализация ----------
    def init_service(self) -> bool:
        if not os.path.exists(self.credentials_path):
            logger.warning(f"Файл ключа Google {self.credentials_path} не найден. Работаем в локальном режиме.")
            return False
        if not self.spreadsheet_id:
            logger.warning("GOOGLE_SPREADSHEET_ID не указан. Работаем в локальном режиме.")
            return False
        try:
            import gspread
            from google.oauth2.service_account import Credentials

            creds = Credentials.from_service_account_file(
                self.credentials_path,
                scopes=["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"],
            )
            self.client = gspread.authorize(creds)
            self._enabled = True
            global SEP
            locale = self._book().fetch_sheet_metadata().get("properties", {}).get("locale", "en_US")
            SEP = "," if locale.startswith(("en", "ja", "zh", "ko", "he", "th")) else ";"
            logger.info(f"Локаль таблицы: {locale}, разделитель формул: '{SEP}'")
            logger.info("Успешное подключение к Google Sheets API!")
            self._ensure_base_sheets()
            return True
        except Exception as e:
            logger.error(f"Ошибка при инициализации Google Sheets: {e}")
            self._enabled = False
            return False

    def _book(self):
        return self.client.open_by_key(self.spreadsheet_id)

    def _ensure_base_sheets(self):
        try:
            book = self._book()
            titles = [ws.title for ws in book.worksheets()]

            if CATALOG_SHEET not in titles:
                ws = book.add_worksheet(title=CATALOG_SHEET, rows=str(len(MP_CATALOG_FULL) + 5), cols="4", index=0)
                ws.update(
                    [["ID", "Название мероприятия", "Количество участников", "Приз"]] + MP_CATALOG_FULL,
                    "A1",
                )
                ws.freeze(rows=1)
                ws.format("A1:D1", {"backgroundColor": C_YELLOW, "textFormat": {"bold": True}, "horizontalAlignment": "CENTER"})
                ws.format(f"A2:D{len(MP_CATALOG_FULL) + 1}", {"horizontalAlignment": "CENTER"})
                book.batch_update({"requests": [self._width_req(ws.id, i, w) for i, w in enumerate([70, 240, 180, 110])]})
        except Exception as e:
            logger.error(f"Ошибка подготовки базовых листов: {e}")

    # ---------- вспомогательные запросы оформления ----------
    @staticmethod
    def _rng(sheet_id, r1, r2, c1, c2):
        return {"sheetId": sheet_id, "startRowIndex": r1, "endRowIndex": r2, "startColumnIndex": c1, "endColumnIndex": c2}

    @staticmethod
    def _width_req(sheet_id, col, px):
        return {"updateDimensionProperties": {
            "range": {"sheetId": sheet_id, "dimension": "COLUMNS", "startIndex": col, "endIndex": col + 1},
            "properties": {"pixelSize": px}, "fields": "pixelSize"}}

    def _fmt_req(self, rng, bg, bold=False, size=12):
        return {"repeatCell": {
            "range": rng,
            "cell": {"userEnteredFormat": {
                "backgroundColor": bg,
                "horizontalAlignment": "CENTER",
                "verticalAlignment": "MIDDLE",
                "wrapStrategy": "WRAP",
                "textFormat": {"bold": bold, "fontSize": size},
            }},
            "fields": "userEnteredFormat(backgroundColor,horizontalAlignment,verticalAlignment,wrapStrategy,textFormat)"}}

    def _border_req(self, rng):
        b = {"style": "SOLID", "color": C_BORDER}
        return {"updateBorders": {"range": rng, "top": b, "bottom": b, "left": b, "right": b,
                                  "innerHorizontal": b, "innerVertical": b}}

    # ---------- лист дня ----------
    def _get_or_create_day_sheet(self, event_date: str):
        book = self._book()
        title = _sheet_title(event_date)
        try:
            return book.worksheet(title)
        except Exception:
            pass

        # Позиция: листы дат идут по порядку после служебных листов
        worksheets = book.worksheets()
        target = datetime.strptime(event_date, "%Y-%m-%d")
        index = len(worksheets)
        for ws in worksheets:
            if DATE_SHEET_RE.match(ws.title) and datetime.strptime(ws.title, "%d.%m.%Y") > target:
                index = ws.index
                break

        ncols = len(HEADERS)
        last_row = FIRST_DATA_ROW + PREFILL_ROWS - 1
        ws = book.add_worksheet(title=title, rows=str(last_row + 20), cols=str(ncols), index=index)
        sid = ws.id

        d = target
        values = [
            [f'="Всего МП: "&COUNT(B{FIRST_DATA_ROW}:B)'] + [""] * (ncols - 1),
            [f"{d.strftime('%d.%m.%Y')} ({WEEKDAYS[d.weekday()]})"] + [""] * (ncols - 1),
            HEADERS,
        ]
        for r in range(FIRST_DATA_ROW, last_row + 1):
            f = _row_formulas(r)
            values.append([f["A"], "", f["C"], "", "", "", f["G"], f["H"], ""])
        ws.update(values, "A1", value_input_option="USER_ENTERED")

        requests = [
            {"mergeCells": {"range": self._rng(sid, 0, 1, 0, ncols), "mergeType": "MERGE_ALL"}},
            {"mergeCells": {"range": self._rng(sid, 1, 2, 0, ncols), "mergeType": "MERGE_ALL"}},
            self._fmt_req(self._rng(sid, 0, 1, 0, ncols), C_GREY, bold=True),
            self._fmt_req(self._rng(sid, 1, 2, 0, ncols), C_YELLOW, bold=True, size=13),
            self._fmt_req(self._rng(sid, 2, 3, 0, ncols), C_WHITE, bold=True),
            self._fmt_req(self._rng(sid, 3, last_row, 0, ncols), C_CREAM),
            self._border_req(self._rng(sid, 0, last_row, 0, ncols)),
            {"updateSheetProperties": {"properties": {"sheetId": sid, "gridProperties": {"frozenRowCount": 3}},
                                       "fields": "gridProperties.frozenRowCount"}},
            {"updateDimensionProperties": {"range": {"sheetId": sid, "dimension": "ROWS", "startIndex": 0, "endIndex": 3},
                                           "properties": {"pixelSize": 32}, "fields": "pixelSize"}},
        ]
        requests += [self._width_req(sid, i, w) for i, w in enumerate(COL_WIDTHS)]
        book.batch_update({"requests": requests})
        return ws

    def _find_row(self, ws, mp_id: int, time_slot: str) -> Optional[int]:
        rows = ws.get(f"B{FIRST_DATA_ROW}:E")
        norm = time_slot.replace(" ", "")
        for i, row in enumerate(rows):
            if len(row) >= 4 and str(row[0]).strip() == str(mp_id) and str(row[3]).replace(" ", "") == norm:
                return FIRST_DATA_ROW + i
        return None

    # ---------- публичные методы ----------
    async def _run(self, fn, *args):
        if not self._enabled:
            return None
        async with self._lock:
            try:
                return await asyncio.to_thread(fn, *args)
            except Exception as e:
                logger.error(f"Ошибка Google Sheets ({fn.__name__}): {e}")
                return None

    def _rewrite_sorted(self, ws, rows_to_write: list, clear_extra: int = 0):
        """Сортирует строки по времени (сверху раньше, снизу позже) и записывает в лист"""
        ncols = len(HEADERS)
        normalized = []
        for r in rows_to_write:
            padded = list(r) + [""] * (ncols - len(r))
            normalized.append(padded[:ncols])
        normalized.sort(key=lambda r: _time_sort_key(r[4]))

        if normalized:
            ws.update(normalized, f"A{FIRST_DATA_ROW}", value_input_option="USER_ENTERED")
        if clear_extra > 0:
            start_clear = FIRST_DATA_ROW + len(normalized)
            end_clear = start_clear + clear_extra - 1
            ws.batch_clear([f"A{start_clear}:J{end_clear}"])

    def _sort_day_sheet(self, ws):
        """Читает заполненные строки листа дня и сортирует их по времени"""
        all_rows = ws.get(f"A{FIRST_DATA_ROW}:J")
        filled = [r for r in all_rows if len(r) > 1 and str(r[1]).strip()]
        if len(filled) > 1:
            self._rewrite_sorted(ws, filled)

    async def add_mp(self, event_date: str, mp_id: int, time_slot: str, nickname: str, record_id: int):
        """Записывает МП в лист нужной даты и сортирует строки по времени"""
        def _add():
            ws = self._get_or_create_day_sheet(event_date)
            col_b = ws.col_values(2)[FIRST_DATA_ROW - 1:]
            row = FIRST_DATA_ROW + next((i for i, v in enumerate(col_b) if not str(v).strip()), len(col_b))
            info = next((r for r in MP_CATALOG_FULL if r[0] == mp_id), None)
            title = info[1] if info else ""
            participants = info[2] if info else ""
            prize = info[3] if info else ""
            ws.update([[record_id, mp_id, title, "", time_slot, "", participants, prize, nickname, ""]],
                      f"A{row}", value_input_option="USER_ENTERED")
            if row >= FIRST_DATA_ROW + PREFILL_ROWS:
                sid = ws.id
                self._book().batch_update({"requests": [
                    self._fmt_req(self._rng(sid, row - 1, row, 0, len(HEADERS)), C_CREAM),
                    self._border_req(self._rng(sid, row - 1, row, 0, len(HEADERS))),
                ]})
            self._sort_day_sheet(ws)
        await self._run(_add)

    async def replace_nickname(self, event_date: str, mp_id: int, time_slot: str, nickname: str):
        def _replace():
            ws = self._get_or_create_day_sheet(event_date)
            row = self._find_row(ws, mp_id, time_slot)
            if row:
                ws.update_acell(f"I{row}", nickname)
        await self._run(_replace)

    async def update_time(self, event_date: str, mp_id: int, old_time: str, new_time: str):
        def _upd():
            ws = self._get_or_create_day_sheet(event_date)
            row = self._find_row(ws, mp_id, old_time)
            if row:
                ws.update_acell(f"E{row}", new_time)
                self._sort_day_sheet(ws)
        await self._run(_upd)

    async def delete_mp(self, event_date: str, record_id: int, mp_id: Optional[int] = None, time_slot: str = ""):
        """Удаляет строку МП из листа дня и сдвигает оставшиеся строки вверх"""
        def _del():
            try:
                ws = self._book().worksheet(_sheet_title(event_date))
            except Exception:
                return
            all_rows = ws.get(f"A{FIRST_DATA_ROW}:J")
            filled = [r for r in all_rows if len(r) > 1 and str(r[1]).strip()]
            norm_time = time_slot.replace(" ", "")
            kept = []
            removed = False
            for r in filled:
                if not removed and str(r[0]).strip() == str(record_id):
                    removed = True
                    continue
                kept.append(r)
            if not removed and mp_id is not None and norm_time:
                for r in filled:
                    if (
                        not removed
                        and len(r) >= 5
                        and str(r[1]).strip() == str(mp_id)
                        and str(r[4]).replace(" ", "") == norm_time
                    ):
                        removed = True
                        continue
                    kept.append(r)
            if removed:
                self._rewrite_sorted(ws, kept, clear_extra=len(filled) - len(kept))
        await self._run(_del)

    async def add_report(self, event_date: str, mp_id: int, time_slot: str, link: str, people_count: str, issues: str):
        """Записывает отчёт о проведении МП: ссылку (D), факт людей (F) и проблемы (J)"""
        def _rep():
            ws = self._get_or_create_day_sheet(event_date)
            row = self._find_row(ws, mp_id, time_slot)
            if row:
                ws.update_acell(f"D{row}", link)
                ws.update_acell(f"F{row}", people_count)
                ws.update_acell(f"J{row}", issues)
        await self._run(_rep)

    async def clear_sheets(self):
        """Удаляет все листы дат (справочник не трогаем)"""
        def _clear():
            book = self._book()
            for ws in book.worksheets():
                if DATE_SHEET_RE.match(ws.title):
                    book.del_worksheet(ws)
        await self._run(_clear)


_sheets_instance: Optional[GoogleSheetsService] = None


def init_sheets_service(credentials_path: str, spreadsheet_id: str) -> GoogleSheetsService:
    global _sheets_instance
    _sheets_instance = GoogleSheetsService(credentials_path, spreadsheet_id)
    _sheets_instance.init_service()
    return _sheets_instance


def get_sheets_service() -> Optional[GoogleSheetsService]:
    return _sheets_instance
