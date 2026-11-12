import logging
from datetime import datetime, date, timedelta
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from database.repository import Repository

logger = logging.getLogger(__name__)

async def send_daily_mp_summary(api):
    """Ежедневная утренняя рассылка МП на сегодня и напоминаний по ЧС/заметкам"""
    today_str = date.today().strftime("%Y-%m-%d")
    tomorrow_str = (date.today() + timedelta(days=1)).strftime("%Y-%m-%d")

    active_chats = await Repository.get_all_active_chats()
    if not active_chats:
        return

    for peer_id in active_chats:
        try:
            events_today = await Repository.get_events_for_date(peer_id, today_str)
            events_tomorrow = await Repository.get_events_for_date(peer_id, tomorrow_str)
            notes = await Repository.get_notes_for_date(peer_id, today_str)

            if not events_today and not events_tomorrow and not notes:
                continue

            lines = [f"📅 🔔 Ежедневная сводка на {date.today().strftime('%d.%m.%Y')}:\n"]

            if events_today:
                lines.append("⚡ Запланированные МП на СЕГОДНЯ:")
                for ev in events_today:
                    slot = ev.get("time_slot") or "Время не указано"
                    lines.append(f"• {slot} | {ev.get('nickname')} | {ev.get('title')}")
                lines.append("")

            if events_tomorrow:
                lines.append("📌 Запланированные МП на ЗАВТРА:")
                for ev in events_tomorrow:
                    slot = ev.get("time_slot") or "Время не указано"
                    lines.append(f"• {slot} | {ev.get('nickname')} | {ev.get('title')}")
                lines.append("")

            if notes:
                lines.append("📋 Актуальные записи / ЧС:")
                for n in notes:
                    target = n.get("target_user") or "Общее"
                    text = n.get("note_text")
                    end = f" до {n.get('end_date')}" if n.get('end_date') else ""
                    lines.append(f"• [{target}] {text}{end}")

            await api.messages.send(
                peer_id=peer_id,
                message="\n".join(lines),
                random_id=0
            )
        except Exception as e:
            logger.error(f"Ошибка отправки ежедневной сводки в беседу {peer_id}: {e}")

def setup_scheduler(api) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="Europe/Moscow")
    # Рассылка каждое утро в 09:00 по МСК
    scheduler.add_job(
        send_daily_mp_summary,
        trigger="cron",
        hour=9,
        minute=0,
        args=[api],
        id="daily_mp_summary",
        replace_existing=True
    )
    scheduler.start()
    logger.info("Планировщик задач успешно запущен (09:00 МСК ежедневно).")
    return scheduler

