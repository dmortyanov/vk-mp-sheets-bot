import re
from typing import Optional, Tuple
from vkbottle.bot import Message

async def resolve_target_user(message: Message, api) -> Optional[int]:
    """
    Извлекает ID пользователя из:
    - Ответа на сообщение (reply)
    - Пересланного сообщения
    - Упоминания в тексте ([id123|User], @id123, @domain)
    """
    # 1. Reply
    if message.reply_message and message.reply_message.from_id:
        return message.reply_message.from_id

    # 2. Forwarded message
    if message.fwd_messages and len(message.fwd_messages) > 0:
        return message.fwd_messages[0].from_id

    # 3. Текст сообщения
    text = message.text or ""

    # [id123|Имя]
    match_tag = re.search(r"\[id(\d+)\|[^\]]+\]", text)
    if match_tag:
        return int(match_tag.group(1))

    # @id123
    match_at_id = re.search(r"@id(\d+)", text)
    if match_at_id:
        return int(match_at_id.group(1))

    # Ссылка vk.com/id123 или vk.com/domain
    match_link = re.search(r"(?:vk\.com/|@)([a-zA-Z0-9_\.]+)", text)
    if match_link:
        screen_name = match_link.group(1)
        if screen_name.isdigit():
            return int(screen_name)
        try:
            resolved = await api.utils.resolve_screen_name(screen_name=screen_name)
            if resolved and resolved.object_id and resolved.type.value == "user":
                return resolved.object_id
        except Exception:
            pass

    return None

def parse_date_argument(date_raw: str) -> Optional[str]:
    """
    Преобразует дату формата 26.10.2026 или 26.10 в YYYY-MM-DD
    """
    from datetime import datetime, date
    raw = date_raw.strip()
    # DD.MM.YYYY
    try:
        dt = datetime.strptime(raw, "%d.%m.%Y")
        return dt.strftime("%Y-%m-%d")
    except ValueError:
        pass

    # DD.MM
    try:
        current_year = date.today().year
        dt = datetime.strptime(f"{raw}.{current_year}", "%d.%m.%Y")
        return dt.strftime("%Y-%m-%d")
    except ValueError:
        pass

    return None

