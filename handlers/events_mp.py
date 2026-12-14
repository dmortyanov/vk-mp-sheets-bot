import re
import json
from datetime import date, timedelta
from vkbottle.bot import BotLabeler, Message
from vkbottle import Keyboard, KeyboardButtonColor, Callback
from config import OWNER_ID
from database.repository import Repository
from database.mp_catalog import get_mp_title_by_id, search_mp_catalog, find_mp_id
from services.google_sheets import get_sheets_service
from utils.resolver import parse_date_argument

labeler = BotLabeler()

DATE_TOKEN = re.compile(r"^\d{1,2}\.\d{1,2}(\.\d{2,4})?$")


def tomorrow_str() -> str:
    return (date.today() + timedelta(days=1)).strftime("%Y-%m-%d")


def fmt_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}.{m}.{y}"


def parse_mp_args(text: str):
    """
    Разбирает «Ник | МП | Время | [Дата]» или «Ник МП Время [Дата]» (через пробелы).
    МП — ID из базы или название. Возвращает (ник, мп, время, дата_строкой) или None.
    """
    text = text.strip()
    if "|" in text:
        parts = [p.strip() for p in text.split("|")]
        if len(parts) < 3:
            return None
        return parts[0], parts[1], parts[2], (parts[3] if len(parts) > 3 else "")

    tokens = text.split()
    date_raw = ""
    for i in range(len(tokens) - 1, 0, -1):
        if DATE_TOKEN.match(tokens[i]):
            date_raw = tokens.pop(i)
            break
    if len(tokens) < 3:
        return None
    return tokens[0], " ".join(tokens[1:-1]), tokens[-1], date_raw


def time_category_of(time_slot: str) -> str:
    low = time_slot.lower()
    if "утр" in low:
        return "утро"
    if "ден" in low or "днем" in low:
        return "день"
    if "вечер" in low or "ноч" in low:
        return "вечер"
    if ":" in time_slot:
        try:
            hour = int(time_slot.split(":")[0])
            return "утро" if 5 <= hour < 12 else "день" if hour < 17 else "вечер"
        except ValueError:
            pass
    return ""


@labeler.message(text=["/мп", "/мп <arg>", "мп", "мп <arg>"])
async def cmd_mp_list(message: Message, arg: str = ""):
    """Список занятых МП на завтра (по умолчанию), сегодня или дату"""
    arg = arg.strip().lower()
    if not arg or arg in ("завтра", "tomorrow"):
        target_date = tomorrow_str()
    elif arg in ("сегодня", "today"):
        target_date = date.today().strftime("%Y-%m-%d")
    else:
        target_date = parse_date_argument(arg)
        if not target_date:
            return await message.reply("❌ Неверный формат даты. Пример: /мп завтра, /мп сегодня или /мп 26.10.2026")

    events = await Repository.get_events_for_date(message.peer_id, target_date)
    if not events:
        return await message.reply(
            f"📅 МП на {fmt_date(target_date)}:\n\n"
            f"🏖️ Пока нет занятых МП!\n"
            f"💡 Занять: /мп_занять Ник | ID | Время"
        )

    lines = [f"📅 Занятые МП на {fmt_date(target_date)}:\n"]
    for idx, ev in enumerate(events, 1):
        clean_title = re.sub(r"^#\d+\s+", "", ev["title"])
        lines.append(f"{idx}. {ev['time_slot']} — {clean_title} (Ник: {ev['nickname']}) [запись {ev['id']}]")
    lines.append("\n💡 Изменить время: /мп_время [номер записи]")
    lines.append("💡 Удалить МП: /мп_удалить [номер записи]")
    lines.append("💡 Заменить проводящего: /замена Ник ID Время")
    await message.reply("\n".join(lines))


@labeler.message(text=["/мп_база <query>", "/мп_база", "мп_база <query>", "мп_база", "/мп_каталог <query>", "/мп_каталог"])
async def cmd_mp_catalog(message: Message, query: str = ""):
    """Поиск по справочнику МП"""
    q = query.strip()
    if q:
        if q.isdigit():
            title = get_mp_title_by_id(int(q))
            if not title:
                return await message.reply(f"❌ МП с ID #{q} нет в базе (доступны 1–125).")
            return await message.reply(f"🎯 ID #{q} — «{title}»\n\n💡 Занять: /мп_занять Ник | {q} | 18:00")

        results = search_mp_catalog(q)
        if not results:
            return await message.reply(f"🔍 По запросу «{q}» ничего не найдено.")
        lines = [f"🔍 Найдено по «{q}» ({len(results)}):\n"]
        lines += [f"• ID #{mp_id} — {title}" for mp_id, title in results[:20]]
        if len(results) > 20:
            lines.append(f"\n...и ещё {len(results) - 20}. Уточните запрос.")
        return await message.reply("\n".join(lines))

    sample = [1, 2, 8, 18, 31, 41, 50, 72, 88, 95]
    lines = [
        "📚 База мероприятий (125 МП)\n",
        "⚠️ МП занимаются строго по ID из базы!\n",
        "🔍 Поиск: /мп_база гонки, /мп_база 18\n",
        "📌 Примеры:",
    ] + [f"• ID #{i} — {get_mp_title_by_id(i)}" for i in sample]
    await message.reply("\n".join(lines))


@labeler.message(text=["/мп_занять <text>", "/мп_занять", "мп_занять <text>", "мп_занять"])
async def cmd_mp_take(message: Message, text: str = ""):
    """Занять МП строго по ID: Ник | ID | Время | [Дата]"""
    parsed = parse_mp_args(text) if text.strip() else None
    if not parsed:
        return await message.reply(
            "📋 Формат команды /мп_занять:\n\n"
            "▫️ /мп_занять Ник | ID_МП | Время\n"
            "▫️ /мп_занять Ник | ID_МП | Время | Дата\n\n"
            "⚠️ Название вручную вводить нельзя — только ID из базы!\n"
            "Пример: /мп_занять Alex | 18 | 18:00\n"
            "💡 Поиск ID: /мп_база"
        )

    nickname, raw_mp, time_slot, date_raw = parsed
    if not raw_mp.lstrip("#").isdigit():
        return await message.reply(
            f"❌ «{raw_mp}» — не ID мероприятия.\n"
            "⚠️ Название вручную вводить нельзя, укажите числовой ID из базы.\n"
            "💡 Найти ID: /мп_база <название>"
        )
    mp_id = int(raw_mp.lstrip("#"))
    title = get_mp_title_by_id(mp_id)
    if not title:
        return await message.reply(f"❌ МП с ID #{mp_id} нет в базе (доступны 1–125). Смотрите /мп_база")

    if date_raw:
        event_date = parse_date_argument(date_raw)
        if not event_date:
            return await message.reply("❌ Неверный формат даты. Укажите ДД.ММ или ДД.ММ.ГГГГ")
    else:
        event_date = tomorrow_str()

    full_title = f"#{mp_id} {title}"
    if await Repository.find_active_event(message.peer_id, event_date, full_title, time_slot):
        return await message.reply(
            f"❌ «{title}» на {time_slot} ({fmt_date(event_date)}) уже занято!\n"
            f"💡 Чтобы сменить проводящего: /замена Ник {mp_id} {time_slot}"
        )

    record_id = await Repository.add_event_mp(
        peer_id=message.peer_id,
        user_id=message.from_id,
        nickname=nickname,
        title=full_title,
        event_date=event_date,
        time_slot=time_slot,
        time_category=time_category_of(time_slot),
    )

    sheets = get_sheets_service()
    if sheets:
        await sheets.add_mp(event_date, mp_id, time_slot, nickname, record_id)

    await message.reply(
        f"✅ МП успешно занято!\n\n"
        f"🎪 [#{mp_id}] «{title}»\n"
        f"👤 Проводящий: {nickname}\n"
        f"🕒 Время: {time_slot}\n"
        f"📅 Дата: {fmt_date(event_date)}\n"
        f"🆔 Запись: {record_id}\n\n"
        f"📊 Добавлено в лист «{fmt_date(event_date)}» Google Таблицы."
    )


@labeler.message(text=["/замена <text>", "/замена", "замена <text>", "замена"])
async def cmd_mp_replace(message: Message, text: str = ""):
    """Замена проводящего: /замена Ник Название(или ID) Время [Дата]"""
    parsed = parse_mp_args(text) if text.strip() else None
    if not parsed:
        return await message.reply(
            "📋 Формат команды /замена:\n\n"
            "▫️ /замена Ник Название_МП Время\n"
            "▫️ /замена Ник ID_МП Время\n"
            "▫️ /замена Ник ID_МП Время Дата\n\n"
            "Пример: /замена Alex Far cry 19:00\n"
            "Пример: /замена Alex 18 19:00 26.10.2026\n"
            "Без даты — ищется МП на завтра. Ник — новый проводящий."
        )

    new_nick, mp_query, time_slot, date_raw = parsed
    mp_id = find_mp_id(mp_query)
    if not mp_id:
        hint = search_mp_catalog(mp_query)[:5]
        extra = ("\n\nВозможно, вы имели в виду:\n" + "\n".join(f"• {i} — {t}" for i, t in hint)) if hint else ""
        return await message.reply(f"❌ МП «{mp_query}» не найдено в базе.{extra}")

    if date_raw:
        event_date = parse_date_argument(date_raw)
        if not event_date:
            return await message.reply("❌ Неверный формат даты. Укажите ДД.ММ или ДД.ММ.ГГГГ")
    else:
        event_date = tomorrow_str()

    title = get_mp_title_by_id(mp_id)
    event = await Repository.find_active_event(message.peer_id, event_date, f"#{mp_id} {title}", time_slot)
    if not event:
        return await message.reply(
            f"❌ Занятое МП «{title}» на {time_slot} ({fmt_date(event_date)}) не найдено.\n"
            f"💡 Проверьте список: /мп {fmt_date(event_date)}"
        )

    old_nick = event["nickname"]
    await Repository.update_event_nickname(event["id"], new_nick)

    sheets = get_sheets_service()
    if sheets:
        await sheets.replace_nickname(event_date, mp_id, event["time_slot"], new_nick)

    await message.reply(
        f"🔄 Замена проводящего выполнена!\n\n"
        f"🎪 [#{mp_id}] «{title}»\n"
        f"🕒 {event['time_slot']} • 📅 {fmt_date(event_date)}\n"
        f"👤 Было: {old_nick}\n"
        f"👤 Стало: {new_nick}\n\n"
        f"📊 Google Таблица обновлена."
    )


@labeler.message(text=["/мп_время <event_id>", "/мп_время", "мп_время <event_id>", "мп_время"])
async def cmd_mp_time(message: Message, event_id: str = ""):
    """Изменение времени МП кнопками"""
    if not event_id.strip().isdigit():
        return await message.reply("💡 Укажите номер записи (видно в /мп).\nПример: /мп_время 5")

    ev_id = int(event_id.strip())
    event = await Repository.get_event_by_id(ev_id)
    if not event or event.get("peer_id") != message.peer_id:
        return await message.reply("❌ Запись с таким номером не найдена в этой беседе.")

    def btn(label, t, cat, color):
        return Callback(label, payload=json.dumps({"cmd": "set_time", "ev_id": ev_id, "time": t, "cat": cat})), color

    kb = Keyboard(inline=True)
    kb.add(*btn("🌅 Утро (10:00)", "10:00", "утро", KeyboardButtonColor.PRIMARY))
    kb.add(*btn("☀️ День (15:00)", "15:00", "день", KeyboardButtonColor.POSITIVE))
    kb.row()
    kb.add(*btn("🌙 Вечер (19:00)", "19:00", "вечер", KeyboardButtonColor.SECONDARY))
    kb.add(*btn("🌌 Поздний (21:00)", "21:00", "вечер", KeyboardButtonColor.SECONDARY))

    await message.reply(
        f"⏰ Изменение времени: {event['title']} (Ник: {event['nickname']})\n"
        f"Текущее время: {event['time_slot']}\n\n"
        f"Выберите кнопкой или вручную: /мп_новое_время {ev_id} 18:30",
        keyboard=kb.get_json(),
    )


async def apply_new_time(event: dict, new_time: str, category: str = ""):
    """Меняет время в БД и в Google Таблице"""
    await Repository.update_event_time(event["id"], new_time, category or time_category_of(new_time))
    sheets = get_sheets_service()
    m = re.match(r"#(\d+)", event["title"])
    if sheets and m:
        await sheets.update_time(event["event_date"], int(m.group(1)), event["time_slot"], new_time)


@labeler.message(text=["/мп_новое_время <event_id> <new_time>"])
async def cmd_mp_manual_time(message: Message, event_id: str, new_time: str):
    if not event_id.isdigit():
        return await message.reply("❌ Неверный номер записи.")
    event = await Repository.get_event_by_id(int(event_id))
    if not event or event.get("peer_id") != message.peer_id:
        return await message.reply("❌ Запись не найдена.")
    await apply_new_time(event, new_time)
    await message.reply(f"✅ Время МП {event['title']} изменено: {event['time_slot']} → {new_time}")


@labeler.message(text=["/отчет <text>", "/отчет", "/отчёт <text>", "/отчёт", "отчет <text>", "отчет"])
async def cmd_mp_report(message: Message, text: str = ""):
    """
    Отчёт о проведённом МП (может сдать только тот, кто занимал это МП):
    Формат: /отчет <номер_записи> <ссылка> <кол-во_людей> [проблемы]
    или через |: /отчет <номер_записи> | <ссылка> | <кол-во_людей> | [проблемы]
    """
    raw = text.strip()
    if not raw:
        return await message.reply(
            "📋 Формат команды /отчет:\n\n"
            "▫️ /отчет <номер_записи> <ссылка> <кол-во_людей> [проблемы]\n"
            "▫️ /отчет <номер_записи> | <ссылка> | <кол-во_людей> | [проблемы]\n\n"
            "Пример: /отчет 5 https://vk.com/... 35 Проблем не было\n"
            "💡 Номер записи указан в первом столбце таблицы и в /мп"
        )

    if "|" in raw:
        parts = [p.strip() for p in raw.split("|")]
        if len(parts) < 3:
            return await message.reply("❌ Укажите минимум 3 параметра: номер записи, ссылку и количество людей.")
        ev_id_raw, link, people_count = parts[0], parts[1], parts[2]
        issues = parts[3] if len(parts) > 3 and parts[3] else "Нет"
    else:
        tokens = raw.split(maxsplit=3)
        if len(tokens) < 3:
            return await message.reply("❌ Укажите минимум 3 параметра: номер записи, ссылку и количество людей.")
        ev_id_raw, link, people_count = tokens[0], tokens[1], tokens[2]
        issues = tokens[3].strip() if len(tokens) > 3 and tokens[3].strip() else "Нет"

    if not ev_id_raw.lstrip("#").isdigit():
        return await message.reply("❌ Первым параметром укажите числовой номер записи (видно в таблице и в /мп).")

    ev_id = int(ev_id_raw.lstrip("#"))
    event = await Repository.get_event_by_id(ev_id)
    if not event or event.get("peer_id") != message.peer_id:
        return await message.reply(f"❌ Запись #{ev_id} не найдена в этой беседе.")

    sheets = get_sheets_service()
    m = re.match(r"#(\d+)", event["title"])
    if sheets and m:
        await sheets.add_report(
            event_date=event["event_date"],
            mp_id=int(m.group(1)),
            time_slot=event["time_slot"],
            link=link,
            people_count=people_count,
            issues=issues,
        )

    await message.reply(
        f"✅ Отчёт по МП {event['title']} (запись {ev_id}) принят!\n\n"
        f"🔗 Ссылка: {link}\n"
        f"👥 Было людей: {people_count}\n"
        f"⚠️ Проблемы: {issues}\n\n"
        f"📊 Данные записаны в Google Таблицу."
    )


@labeler.message(text=["/мп_удалить <event_id>", "/мп_удалить", "мп_удалить <event_id>", "мп_удалить", "/удалить_мп <event_id>", "/удалить_мп"])
async def cmd_mp_delete(message: Message, event_id: str = ""):
    """Удаляет мероприятие по номеру записи из базы и Google Таблицы"""
    raw = event_id.strip().lstrip("#")
    if not raw or not raw.isdigit():
        return await message.reply(
            "💡 Укажите номер записи для удаления (видно в первом столбце таблицы и в /мп).\n"
            "Пример: /мп_удалить 5"
        )

    ev_id = int(raw)
    event = await Repository.get_event_by_id(ev_id)
    if not event or event.get("peer_id") != message.peer_id:
        return await message.reply(f"❌ Запись #{ev_id} не найдена в этой беседе.")

    if OWNER_ID != 0 and message.from_id != OWNER_ID and event.get("user_id") != message.from_id:
        return await message.reply("❌ Удалить мероприятие может только владелец бота или тот, кто его занимал.")

    await Repository.delete_event_by_id(ev_id)

    sheets = get_sheets_service()
    m = re.match(r"#(\d+)", event["title"])
    if sheets:
        await sheets.delete_mp(
            event_date=event["event_date"],
            record_id=ev_id,
            mp_id=int(m.group(1)) if m else None,
            time_slot=event["time_slot"],
        )

    clean_title = re.sub(r"^#\d+\s+", "", event["title"])
    await message.reply(
        f"🗑️ Мероприятие удалено!\n\n"
        f"🆔 Запись: {ev_id}\n"
        f"🎪 {clean_title} ({event['time_slot']}, {fmt_date(event['event_date'])})\n"
        f"📊 Строка убрана из Google Таблицы."
    )
