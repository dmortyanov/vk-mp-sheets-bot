import json
from vkbottle.bot import BotLabeler, Message
from vkbottle import Keyboard, KeyboardButtonColor, Callback
from config import OWNER_ID
from database.repository import Repository
from services.google_sheets import get_sheets_service
from utils.resolver import resolve_target_user
from utils.formatters import get_user_mention

labeler = BotLabeler()

def is_owner(from_id: int) -> bool:
    return OWNER_ID == 0 or from_id == OWNER_ID

@labeler.message(text=["/кик <arg>", "/кик", "кик <arg>", "кик"])
async def cmd_kick(message: Message, arg: str = ""):
    """Исключение пользователя из беседы владельцем"""
    if not is_owner(message.from_id):
        return await message.reply("❌ Данная команда доступна только владельцу бота!")

    if message.peer_id < 2000000000:
        return await message.reply("❌ Команда работает только внутри бесед ВКонтакте!")

    target_id = await resolve_target_user(message, message.ctx_api)
    if not target_id:
        return await message.reply(
            "❌ Укажите пользователя для исключения:\n"
            "• Ответом на его сообщение\n"
            "• Упоминанием (@user)\n"
            "• Ссылкой на профиль\n\n"
            "Пример: /кик @username Спам"
        )

    chat_id = message.peer_id - 2000000000
    try:
        await message.ctx_api.messages.remove_chat_user(chat_id=chat_id, member_id=target_id)
        mention = await get_user_mention(target_id, message.ctx_api)
        await message.answer(f"🚪 Пользователь {mention} был исключен из беседы.")
    except Exception as e:
        await message.reply(f"❌ Не удалось исключить пользователя. Убедитесь, что бот является администратором беседы!\nОшибка: {e}")


@labeler.message(text=["/очистка подтвердить", "очистка подтвердить"])
async def cmd_clear_confirmed(message: Message):
    """Прямое подтверждение очистки базы и Google Таблицы"""
    if not is_owner(message.from_id):
        return await message.reply("❌ Только владелец может очищать данные!")

    await execute_clear(message)


@labeler.message(text=["/очистка", "очистка"])
async def cmd_clear_request(message: Message):
    """Запрос на очистку с кнопками подтверждения"""
    if not is_owner(message.from_id):
        return await message.reply("❌ Только владелец может очищать данные!")

    kb = (
        Keyboard(inline=True)
        .add(
            Callback("🗑️ Да, очистить всё", payload=json.dumps({"cmd": "confirm_clear"})),
            color=KeyboardButtonColor.NEGATIVE
        )
        .add(
            Callback("❌ Отмена", payload=json.dumps({"cmd": "cancel_clear"})),
            color=KeyboardButtonColor.SECONDARY
        )
    ).get_json()

    await message.reply(
        "⚠️ ВНИМАНИЕ! Вы собираетесь очистить ВСЕ данные мероприятий и записей в этой беседе и Google Таблице!\n\n"
        "Для подтверждения нажмите кнопку ниже или напишите: /очистка подтвердить",
        keyboard=kb
    )


async def execute_clear(message: Message):
    ev_count = await Repository.clear_all_events(message.peer_id)
    notes_count = await Repository.clear_all_notes(message.peer_id)

    sheets_service = get_sheets_service()
    if sheets_service:
        await sheets_service.clear_sheets()

    await message.answer(
        f"🧹 Очистка данных успешно завершена!\n\n"
        f"• Удалено мероприятий: {ev_count}\n"
        f"• Удалено записей ЧС: {notes_count}\n"
        f"• Google Таблица приведена в исходный вид (очищены строки)."
    )


@labeler.message(text=["/команды", "/помощь", "/help", "команды", "помощь"])
async def cmd_help(message: Message):
    """Список всех команд бота"""
    is_user_owner = is_owner(message.from_id)

    lines = [
        "🤖 Список доступных команд бота:\n",
        "🎪 Мероприятия (МП):",
        "▫️ /мп_база [название или ID] — база мероприятий (все 125 МП из списка)",
        "▫️ /мп — список занятых МП на завтра",
        "▫️ /мп сегодня — список МП на сегодня",
        "▫️ /мп 26.10.2026 — список МП на конкретную дату",
        "▫️ /мп_занять Ник | [ID из базы] | Время — занять МП на завтра",
        "▫️ /мп_занять Ник | [ID из базы] | Время | Дата — занять на конкретную дату",
        "▫️ /мп_откат Ник | [ID или Название] | Время | Причина — отменить МП",
        "▫️ /мп_время [ID] — интерактивно изменить время (кнопками утро/день/вечер)\n",
        "📋 Черный список (ЧС) и напоминания:",
        "▫️ /чс Имя | Дата_с | Дата_по | Причина — внести в ЧС",
        "▫️ /чс_список — список активных записей ЧС на сегодня",
        "▫️ Бот также автоматически понимает: «Коля был занесен в ЧС с 09.11 по 15.11»\n"
    ]

    if is_user_owner:
        lines.extend([
            "👑 Команды владельца:",
            "▫️ /кик [пользователь] — исключить нарушителя из беседы",
            "▫️ /очистка — очистить данные МП и Google Таблицу\n"
        ])

    lines.append("🔔 Ежедневно в 09:00 МСК бот автоматически присылает утреннюю сводку мероприятий и ЧС.")
    await message.reply("\n".join(lines))

