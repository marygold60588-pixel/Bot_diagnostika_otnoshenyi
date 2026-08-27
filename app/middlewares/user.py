from typing import Any, Awaitable, Callable
import logging

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.services.analytics import AnalyticsService
from app.services.user import UserService

logger = logging.getLogger(__name__)


class UserMiddleware(BaseMiddleware):
    def __init__(self) -> None:
        self.settings = get_settings()

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        session: AsyncSession = data["session"]
        settings: Settings = data.get("settings", self.settings)
        data["settings"] = settings

        tg_user = None
        source = None

        if isinstance(event, Message):
            msg, cb = event, None
        elif isinstance(event, CallbackQuery):
            msg, cb = None, event
        else:
            msg = getattr(event, "message", None)
            cb = getattr(event, "callback_query", None)

        if msg is not None:
            if msg.text and msg.text.startswith("/start"):
                parts = msg.text.split(maxsplit=1)
                if len(parts) > 1:
                    source = parts[1].strip()
            tg_user = msg.from_user
        elif cb is not None:
            tg_user = cb.from_user

        if tg_user is None:
            return await handler(event, data)

        user, created = await UserService.get_or_create(
            session,
            telegram_id=tg_user.id,
            username=tg_user.username,
            first_name=tg_user.first_name,
            source=source,
        )
        if source and created:
            user.source = source

        data["user"] = user
        data["user_created"] = created
        if msg is not None:
            text = (msg.text or "").strip()
            fsm = data.get("state")
            fsm_state = await fsm.get_state() if fsm is not None else None
            if user.state == "T08" or text == "холод":
                logger.info(
                    "[T08_DEBUG] middleware telegram_id=%s user_id=%s user.state=%s fsm=%s text=%r",
                    user.telegram_id,
                    user.id,
                    user.state,
                    fsm_state,
                    text,
                )
        return await handler(event, data)
