import json
from pathlib import Path

# Справочник МП (выгружен из таблицы клиента «Проведение Мп.xlsx»)
# Формат строки: [ID, Название, Количество участников, Приз]
_RAW = json.loads((Path(__file__).parent / "mp_catalog.json").read_text(encoding="utf-8"))

MP_CATALOG = {int(r[0]): r[1] for r in _RAW}
MP_CATALOG_FULL = [
    [int(r[0]), r[1], int(r[2]) if r[2] is not None else "", int(r[3]) if r[3] is not None else ""]
    for r in _RAW
]


def get_mp_title_by_id(mp_id: int) -> str | None:
    return MP_CATALOG.get(mp_id)


def find_mp_id(query: str) -> int | None:
    """ID по числу или точному (без учёта регистра) названию"""
    q = query.strip()
    if q.lstrip("#").isdigit():
        mp_id = int(q.lstrip("#"))
        return mp_id if mp_id in MP_CATALOG else None
    low = q.lower()
    for mp_id, title in MP_CATALOG.items():
        if title.lower() == low:
            return mp_id
    return None


def search_mp_catalog(query: str) -> list[tuple[int, str]]:
    q = query.strip().lower()
    return [(mp_id, title) for mp_id, title in MP_CATALOG.items() if q in title.lower()]
