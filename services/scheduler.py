import logging
from datetime import date, timedelta
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from database.repository import Repository

logger = logging.getLogger(__name__)


async def _send_summary_for_day(api, target_date: date, header: str):
    """Отправляет в активные беседы список МП на указанную дату"""
    date_str = target_date.strftime("%Y-%m-%d")
    active_chats = await Repository.get_all_active_chats()
    if not active_chats:
        return

    for peer_id in active_chats:
        try:
            events = await Repository.get_events_for_date(peer_id, date_str)
            if not events:
                continue

            lines = [f"{header} ({target_date.strftime('%d.%m.%Y')}):\n"]
            for ev in events:
                slot = ev.get("time_slot") or "Время не указано"
                lines.append(f"• {slot} | {ev.get('nickname')} | {ev.get('title')}")

            await api.messages.send(
                peer_id=peer_id,
                message="\n".join(lines),
                random_id=0
            )
        except Exception as e:
            logger.error(f"Ошибка отправки сводки в беседу {peer_id}: {e}")


async def send_morning_mp_summary(api):
    """Утренняя рассылка в 08:00 МСК — мероприятия на текущий день"""
    await _send_summary_for_day(api, date.today(), "☀️ 🔔 Напоминание: МП на СЕГОДНЯ")


async def send_evening_mp_summary(api):
    """Вечерняя рассылка в 20:00 МСК — мероприятия на следующий день"""
    await _send_summary_for_day(api, date.today() + timedelta(days=1), "🌙 🔔 Напоминание: МП на ЗАВТРА")


def setup_scheduler(api) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="Europe/Moscow")
    scheduler.add_job(
        send_morning_mp_summary,
        trigger="cron",
        hour=8,
        minute=0,
        args=[api],
        id="morning_mp_summary",
        replace_existing=True
    )
    scheduler.add_job(
        send_evening_mp_summary,
        trigger="cron",
        hour=20,
        minute=0,
        args=[api],
        id="evening_mp_summary",
        replace_existing=True
    )
    scheduler.start()
    logger.info("Планировщик задач успешно запущен (08:00 и 20:00 МСК ежедневно).")
    return scheduler
