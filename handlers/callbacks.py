import json
import logging
from vkbottle.bot import BotLabeler, MessageEvent
from vkbottle import GroupEventType
from database.repository import Repository
from config import OWNER_ID

logger = logging.getLogger(__name__)
labeler = BotLabeler()

@labeler.raw_event(GroupEventType.MESSAGE_EVENT, dataclass=MessageEvent)
async def handle_callback(event: MessageEvent):
    payload = event.payload or {}
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except Exception:
            payload = {}

    cmd = payload.get("cmd")

    # 1. Смена времени МП
    if cmd == "set_time":
        ev_id = payload.get("ev_id")
        new_time = payload.get("time")
        cat = payload.get("cat", "")

        event_data = await Repository.get_event_by_id(ev_id)
        if not event_data or event_data.get("peer_id") != event.peer_id:
            return await event.show_snackbar("❌ Мероприятие не найдено")

        await Repository.update_event_time(ev_id, new_time, cat)
        from handlers.events_mp import apply_new_time
        await apply_new_time(event_data, new_time, cat)
        await event.show_snackbar(f"✅ Время МП #{ev_id} изменено на {new_time} ({cat})")

        # Отправляем сообщение в чат
        await event.ctx_api.messages.send(
            peer_id=event.peer_id,
            message=f"⏰ Время для мероприятия #{ev_id} «{event_data.get('title')}» обновлено на: {new_time} ({cat})",
            random_id=0
        )
        return

    # 2. Подтверждение очистки
    if cmd == "confirm_clear":
        if OWNER_ID != 0 and event.user_id != OWNER_ID:
            return await event.show_snackbar("❌ Только владелец может подтвердить очистку!")

        from handlers.owner import execute_clear
        # Создаем псевдо-сообщение с нужными атрибутами
        class DummyMsg:
            peer_id = event.peer_id
            from_id = event.user_id
            state_dispenser = event.state_dispenser
            async def answer(self, text):
                await event.ctx_api.messages.send(peer_id=event.peer_id, message=text, random_id=0)

        await event.show_snackbar("⏳ Очистка выполняется...")
        await execute_clear(DummyMsg())
        return

    # 3. Отмена очистки
    if cmd == "cancel_clear":
        await event.show_snackbar("Действие отменено.")
        await event.ctx_api.messages.send(
            peer_id=event.peer_id,
            message="❌ Очистка данных отменена.",
            random_id=0
        )
        return

