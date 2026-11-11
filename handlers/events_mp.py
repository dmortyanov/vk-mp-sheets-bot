import json
from datetime import date, timedelta, datetime
from vkbottle.bot import BotLabeler, Message
from vkbottle import Keyboard, KeyboardButtonColor, Callback
from database.repository import Repository
from utils.resolver import parse_date_argument

labeler = BotLabeler()

@labeler.message(text=["/мп", "/мп <arg>", "мп", "мп <arg>"])
async def cmd_mp_list(message: Message, arg: str = ""):
    """Выводит список занятых МП на завтра (по умолчанию) или указанную дату"""
    if message.peer_id < 2000000000:
        return await message.reply("❌ Команда предназначена для использования в беседах!")

    arg = arg.strip().lower()
    target_date = None
    header_title = ""

    if not arg or arg in ("завтра", "tomorrow"):
        target_date = (date.today() + timedelta(days=1)).strftime("%Y-%m-%d")
        header_title = f"завтра ({(date.today() + timedelta(days=1)).strftime('%d.%m.%Y')})"
    elif arg in ("сегодня", "today"):
        target_date = date.today().strftime("%Y-%m-%d")
        header_title = f"сегодня ({date.today().strftime('%d.%m.%Y')})"
    else:
        parsed = parse_date_argument(arg)
        if parsed:
            target_date = parsed
            header_title = f"{arg}"
        else:
            return await message.reply("❌ Неверный формат даты. Пример: /мп завтра, /мп сегодня или /мп 26.10.2026")

    events = await Repository.get_events_for_date(message.peer_id, target_date)
    if not events:
        return await message.reply(
            f"📅 Список мероприятий на {header_title}:\n\n"
            f"🏖️ На этот день пока нет занятых МП!\n"
            f"💡 Чтобы занять, используйте: /мп_занять Ник | Название | Время"
        )

    lines = [f"📅 Список занятых мероприятий на {header_title}:\n"]
    for idx, ev in enumerate(events, 1):
        slot = ev.get("time_slot")
        cat = f" ({ev.get('time_category')})" if ev.get("time_category") else ""
        lines.append(f"{idx}. {slot}{cat} — {ev.get('title')} (Ник: {ev.get('nickname')}) [ID: {ev.get('id')}]")

    lines.append("\n💡 Изменить время: /мп_время [ID]")
    lines.append("💡 Отменить МП: /мп_откат Ник | Название | Время | Причина")
    await message.reply("\n".join(lines))


@labeler.message(text=["/мп_занять <text>", "/мп_занять", "мп_занять <text>", "мп_занять"])
async def cmd_mp_take(message: Message, text: str = ""):
    """
    Занять мероприятие:
    Формат: Ник | Название | Время | [Дата]
    Пример: Alex | Захват поезда | 18:00
    Пример с датой: Alex | Захват поезда | 18:00 | 26.10.2026
    """
    if not text.strip():
        return await message.reply(
            "📋 Формат команды /мп_занять:\n\n"
            "▫️ /мп_занять Ник | Название МП | Время\n"
            "▫️ /мп_занять Ник | Название МП | Время | Дата\n\n"
            "Пример: /мп_занять Alex | Битва за завод | 18:00\n"
            "Если дата не указана, мероприятие занимает слот на завтра."
        )

    parts = [p.strip() for p in text.split("|")]
    if len(parts) < 3:
        return await message.reply("❌ Недостаточно данных. Используйте разделитель | (Ник | Название | Время)")

    nickname = parts[0]
    title = parts[1]
    time_slot = parts[2]

    # Дата (по умолчанию завтра)
    if len(parts) >= 4 and parts[3]:
        parsed = parse_date_argument(parts[3])
        if not parsed:
            return await message.reply("❌ Неверный формат даты. Укажите в формате ДД.ММ или ДД.ММ.ГГГГ")
        event_date = parsed
    else:
        event_date = (date.today() + timedelta(days=1)).strftime("%Y-%m-%d")

    # Автоматическое определение категории времени (утро/день/вечер) если возможно
    time_category = ""
    lower_time = time_slot.lower()
    if any(w in lower_time for w in ["утро", "утром"]):
        time_category = "утро"
    elif any(w in lower_time for w in ["день", "днем"]):
        time_category = "день"
    elif any(w in lower_time for w in ["вечер", "вечером", "ночь"]):
        time_category = "вечер"
    elif ":" in time_slot:
        try:
            hour = int(time_slot.split(":")[0])
            if 5 <= hour < 12:
                time_category = "утро"
            elif 12 <= hour < 17:
                time_category = "день"
            else:
                time_category = "вечер"
        except Exception:
            pass

    event_id = await Repository.add_event_mp(
        peer_id=message.peer_id,
        user_id=message.from_id,
        nickname=nickname,
        title=title,
        event_date=event_date,
        time_slot=time_slot,
        time_category=time_category
    )

    # Синхронизация с Google Sheets (через контекст или глобальный сервис)
    sheets_service = getattr(message.state_dispenser, "sheets_service", None)
    if sheets_service:
        await sheets_service.append_event_mp(
            event_id=event_id,
            event_date=event_date,
            time_slot=time_slot,
            time_category=time_category,
            nickname=nickname,
            title=title
        )

    cat_text = f" ({time_category})" if time_category else ""
    await message.reply(
        f"✅ Мероприятие успешно занято!\n\n"
        f"🆔 ID записи: #{event_id}\n"
        f"👤 Никнейм: {nickname}\n"
        f"🎪 Мероприятие: {title}\n"
        f"🕒 Время: {time_slot}{cat_text}\n"
        f"📅 Дата: {event_date}\n\n"
        f"📊 Данные сохранены и отправлены в Google Таблицу."
    )


@labeler.message(text=["/мп_откат <text>", "/мп_откат", "мп_откат <text>", "мп_откат"])
async def cmd_mp_rollback(message: Message, text: str = ""):
    """
    Отменить МП:
    Формат: Никнейм | Название мп | время | причина отката
    """
    if not text.strip():
        return await message.reply(
            "📋 Формат команды /мп_откат:\n\n"
            "▫️ /мп_откат Никнейм | Название МП | Время | Причина отката\n\n"
            "Пример: /мп_откат Alex | Захват поезда | 18:00 | Не собрали состав"
        )

    parts = [p.strip() for p in text.split("|")]
    if len(parts) < 4:
        return await message.reply("❌ Укажите все 4 параметра через | (Ник | Название | Время | Причина)")

    nickname = parts[0]
    title = parts[1]
    time_slot = parts[2]
    reason = parts[3]

    cancelled_id = await Repository.cancel_event_mp(
        peer_id=message.peer_id,
        nickname=nickname,
        title=title,
        time_slot=time_slot,
        reason=reason
    )

    if not cancelled_id:
        return await message.reply("❌ Активное мероприятие с такими параметрами не найдено.")

    # Синхронизация статуса отката с Google Sheets
    sheets_service = getattr(message.state_dispenser, "sheets_service", None)
    if sheets_service:
        await sheets_service.update_event_status_cancelled(cancelled_id, reason)

    await message.reply(
        f"⚠️ Мероприятие #{cancelled_id} успешно отменено (откат)!\n\n"
        f"👤 Никнейм: {nickname}\n"
        f"🎪 Мероприятие: {title}\n"
        f"📝 Причина: {reason}\n\n"
        f"Статус обновлен в базе и Google Таблице."
    )


@labeler.message(text=["/мп_время <event_id>", "/мп_время", "мп_время <event_id>", "мп_время"])
async def cmd_mp_time(message: Message, event_id: str = ""):
    """
    Изменить время одного из МП с помощью интерактивных кнопок (утро / день / вечер).
    """
    if not event_id.strip() or not event_id.strip().isdigit():
        return await message.reply(
            "💡 Укажите ID мероприятия для изменения времени.\n"
            "Посмотреть список с ID можно командой: /мп\n\n"
            "Пример: /мп_время 5"
        )

    ev_id = int(event_id.strip())
    event = await Repository.get_event_by_id(ev_id)
    if not event or event.get("peer_id") != message.peer_id:
        return await message.reply("❌ Мероприятие с таким ID не найдено в этой беседе.")

    # Создаем инлайн-кнопки выбора времени
    kb = (
        Keyboard(inline=True)
        .add(
            Callback("🌅 Утро (10:00)", payload=json.dumps({"cmd": "set_time", "ev_id": ev_id, "time": "10:00", "cat": "утро"})),
            color=KeyboardButtonColor.PRIMARY
        )
        .add(
            Callback("☀️ День (15:00)", payload=json.dumps({"cmd": "set_time", "ev_id": ev_id, "time": "15:00", "cat": "день"})),
            color=KeyboardButtonColor.POSITIVE
        )
        .row()
        .add(
            Callback("🌙 Вечер (19:00)", payload=json.dumps({"cmd": "set_time", "ev_id": ev_id, "time": "19:00", "cat": "вечер"})),
            color=KeyboardButtonColor.SECONDARY
        )
        .add(
            Callback("🌌 Поздний вечер (21:00)", payload=json.dumps({"cmd": "set_time", "ev_id": ev_id, "time": "21:00", "cat": "вечер"})),
            color=KeyboardButtonColor.SECONDARY
        )
    ).get_json()

    await message.reply(
        f"⏰ Изменение времени для мероприятия #{ev_id}:\n"
        f"«{event.get('title')}» (Ник: {event.get('nickname')})\n"
        f"Текущее время: {event.get('time_slot')}\n\n"
        f"Выберите новое время кнопками ниже или напишите новое время вручную в формате:\n"
        f"/мп_новое_время {ev_id} 18:30",
        keyboard=kb
    )


@labeler.message(text=["/мп_новое_время <event_id> <new_time>"])
async def cmd_mp_manual_time(message: Message, event_id: str, new_time: str):
    """Ручной ввод любого времени"""
    if not event_id.isdigit():
        return await message.reply("❌ Неверный ID мероприятия.")

    ev_id = int(event_id)
    event = await Repository.get_event_by_id(ev_id)
    if not event or event.get("peer_id") != message.peer_id:
        return await message.reply("❌ Мероприятие не найдено.")

    await Repository.update_event_time(ev_id, new_time_slot=new_time, new_category="")
    await message.reply(f"✅ Время мероприятия #{ev_id} успешно изменено на: {new_time}")
