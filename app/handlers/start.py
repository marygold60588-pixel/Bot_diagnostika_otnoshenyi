import logging

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models import User
from app.handlers.engagement import activate_feedback_fsm
from app.handlers.s2 import activate_insight_fsm
from app.handlers.test import activate_t08_fsm
from app.services.analytics import AnalyticsService
from app.services.screens import ScreenRenderer
from app.services.user import UserService

logger = logging.getLogger(__name__)
router = Router(name="start")


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    session: AsyncSession,
    user: User,
    settings: Settings,
    user_created: bool,
    state: FSMContext | None = None,
) -> None:
    resumed = not user_created
    await AnalyticsService.track_bot_start(session, user, user.source, resumed=resumed)

    screen = UserService.resolve_resume_state(user)
    logger.info(
        "[MEDIA_DEBUG] /start user_created=%s user.state=%s screen_id=%s",
        user_created,
        user.state,
        screen,
    )
    await ScreenRenderer.render(message, session, user, settings, screen)
    await activate_feedback_fsm(user, state)
    await activate_insight_fsm(user, state)
    await activate_t08_fsm(user, state)


@router.message(Command("home"))
async def cmd_home(
    message: Message,
    session: AsyncSession,
    user: User,
    settings: Settings,
) -> None:
    if user.consent_at is None:
        await message.answer("Главный экран откроется после согласия на диагностику.")
        return
    if user.funnel_status in {"paid", "active"}:
        await ScreenRenderer.render(message, session, user, settings, "H00_paid")
        return
    await ScreenRenderer.render(message, session, user, settings, "H00_home")
