import asyncio
import logging
from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from app.config import get_settings
from app.db.session import init_db
from app.handlers.engagement import router as engagement_router
from app.handlers.s2 import router as s2_router
from app.handlers.start import router as start_router
from app.handlers.test import router as test_router
from app.middlewares.db import DbSessionMiddleware
from app.middlewares.user import UserMiddleware

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main() -> None:
    settings = get_settings()
    Path("data").mkdir(exist_ok=True)

    await init_db()
    logger.info("Database initialized url=%s", settings.database_url)

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.MARKDOWN),
    )
    dp = Dispatcher(storage=MemoryStorage())

    dp.update.middleware(DbSessionMiddleware())
    dp.update.middleware(UserMiddleware())

    dp.include_router(start_router)
    dp.include_router(s2_router)
    dp.include_router(engagement_router)
    dp.include_router(test_router)

    for r in (start_router, s2_router, engagement_router, test_router):
        for handler in r.message.handlers:
            filter_names = []
            for item in handler.filters or []:
                callback = item.callback
                filter_names.append(getattr(callback, "__name__", type(callback).__name__))
            logger.info(
                "[HANDLERS] router=%s handler=%s filters=%s",
                r.name,
                getattr(handler.callback, "__name__", str(handler.callback)),
                filter_names,
            )

    logger.info("Bot starting polling...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
