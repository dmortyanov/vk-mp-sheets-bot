import sys
import asyncio
import logging
from vkbottle import Bot
from config import VK_TOKEN, GOOGLE_SERVICE_ACCOUNT_FILE, GOOGLE_SPREADSHEET_ID
from database.db import init_db
from services.google_sheets import init_sheets_service, get_sheets_service
from services.scheduler import setup_scheduler
from handlers import (
    owner_labeler,
    events_mp_labeler,
    notes_blacklist_labeler,
    callbacks_labeler
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("VKBot")

async def main():
    if not VK_TOKEN:
        logger.error("❌ Переменная VK_TOKEN не установлена в .env файле!")
        return

    logger.info("🚀 Инициализация базы данных...")
    await init_db()

    # Инициализация сервиса Google Sheets
    sheets_service = init_sheets_service(
        credentials_path=GOOGLE_SERVICE_ACCOUNT_FILE,
        spreadsheet_id=GOOGLE_SPREADSHEET_ID
    )
    if sheets_service and sheets_service._enabled:
        logger.info("📊 Сервис Google Таблиц успешно подключен и активен.")
    else:
        logger.warning("⚠️ Сервис Google Таблиц работает в локальном режиме (файл ключа или ID таблицы не настроены).")

    bot = Bot(token=VK_TOKEN)

    # Регистрация хэндлеров
    bot.labeler.load(owner_labeler)
    bot.labeler.load(events_mp_labeler)
    bot.labeler.load(notes_blacklist_labeler)
    bot.labeler.load(callbacks_labeler)

    # Запуск планировщика ежедневных уведомлений
    scheduler = setup_scheduler(bot.api)

    logger.info("🤖 Бот запускается в режиме LongPoll...")
    await bot.run_polling()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Бот остановлен пользователем.")

