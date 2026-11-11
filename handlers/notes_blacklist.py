import re
from datetime import date, datetime
from vkbottle.bot import BotLabeler, Message
from database.repository import Repository
from utils.resolver import parse_date_argument

labeler = BotLabeler()

@labeler.message(text=["/чс <text>", "/чс", "чс <text>", "чс"])
async def cmd_add_blacklist(message: Message, text: str = ""):
    """
    Занесение в ЧС / памятка по срокам:
    Формат: /чс Имя/Ник | Дата_с | Дата_по | Причина/Инфо
    Пример: /чс Коля | 09.11 | 15.11 | Оскорбления
    """
    if not text.strip():
        return await message.reply(
            "📋 Формат команды /чс:\n\n"
            "▫️ /чс Имя | Дата_с | Дата_по | Причина\n"
            "Пример: /чс Коля | 09.11 | 15.11 | Нарушение правил беседы\n\n"
            "Также бот автоматически понимает фразы вроде:\n"
            "«Коля был занесен в ЧС с 09.11 по 15.11»"
        )

    parts = [p.strip() for p in text.split("|")]
    if len(parts) < 3:
        return await message.reply("❌ Укажите данные через | (Имя | Дата_с | Дата_по | Причина)")

    target_user = parts[0]
    start_raw = parts[1]
    end_raw = parts[2]
    reason = parts[3] if len(parts) > 3 else "Занесен в ЧС"

    start_date = parse_date_argument(start_raw) or date.today().strftime("%Y-%m-%d")
    end_date = parse_date_argument(end_raw)

    note_id = await Repository.add_note_blacklist(
        peer_id=message.peer_id,
        author_id=message.from_id,
        target_user=target_user,
        note_text=reason,
        start_date=start_date,
        end_date=end_date
    )

    # Google Sheets
    sheets_service = getattr(message.state_dispenser, "sheets_service", None)
    if sheets_service:
        await sheets_service.append_note(
            note_id=note_id,
            target_user=target_user,
            note_text=reason,
            start_date=start_date,
            end_date=end_date
        )

    end_str = f" по {end_date}" if end_date else " (бессрочно)"
    await message.reply(
        f"📋 Запись успешно внесена в ЧС / базу!\n\n"
        f"🆔 ID: #{note_id}\n"
        f"👤 Нарушитель: {target_user}\n"
        f"📅 Срок: с {start_date}{end_str}\n"
        f"📝 Причина: {reason}\n\n"
        f"Синхронизировано с Google Таблицей."
    )


@labeler.message(text=["/чс_список", "чс_список", "/чслист", "чслист"])
async def cmd_list_blacklist(message: Message):
    """Показывает актуальный список ЧС и заметок на сегодня"""
    today_str = date.today().strftime("%Y-%m-%d")
    notes = await Repository.get_notes_for_date(message.peer_id, today_str)

    if not notes:
        return await message.reply("🟢 На сегодняшний день активных записей в ЧС нет!")

    lines = [f"📋 Актуальный список ЧС на {date.today().strftime('%d.%m.%Y')}:\n"]
    for idx, n in enumerate(notes, 1):
        end = f" (до {n.get('end_date')})" if n.get('end_date') else " (бессрочно)"
        lines.append(f"{idx}. {n.get('target_user')} — {n.get('note_text')}{end}")

    await message.reply("\n".join(lines))


# Автоматический перехват свободного текста: "Коля был занесен в ЧС с 09 по 15"
@labeler.message()
async def catch_natural_blacklist_phrase(message: Message):
    text = (message.text or "").strip()
    # Регулярка для фраз вида "... был(а) занесен(а) в чс с DD(.MM) по DD(.MM)"
    pattern = re.compile(
        r"^(?P<user>.+?)\s+был[ао]?\s+занесен[ао]?\s+в\s+чс\s+с\s+(?P<start>\d{1,2}(?:\.\d{1,2}(?:\.\d{2,4})?)?)\s+(?:по|до)\s+(?P<end>\d{1,2}(?:\.\d{1,2}(?:\.\d{2,4})?)?)(?:\s+(?:за|по причине|из-за)\s+(?P<reason>.+))?$",
        re.IGNORECASE
    )
    match = pattern.search(text)
    if not match:
        return

    target_user = match.group("user").strip()
    start_raw = match.group("start").strip()
    end_raw = match.group("end").strip()
    reason = match.group("reason") or "Занесение в ЧС"

    start_date = parse_date_argument(start_raw) or date.today().strftime("%Y-%m-%d")
    end_date = parse_date_argument(end_raw)

    note_id = await Repository.add_note_blacklist(
        peer_id=message.peer_id,
        author_id=message.from_id,
        target_user=target_user,
        note_text=reason.strip(),
        start_date=start_date,
        end_date=end_date
    )

    sheets_service = getattr(message.state_dispenser, "sheets_service", None)
    if sheets_service:
        await sheets_service.append_note(
            note_id=note_id,
            target_user=target_user,
            note_text=reason.strip(),
            start_date=start_date,
            end_date=end_date
        )

    end_str = f" по {end_date}" if end_date else ""
    await message.reply(
        f"🤖 Распознано и сохранено в ЧС:\n\n"
        f"👤 Нарушитель: {target_user}\n"
        f"📅 Период: с {start_date}{end_str}\n"
        f"📝 Причина: {reason.strip()}\n"
        f"📊 Запись #{note_id} внесена в Google Таблицу."
    )
