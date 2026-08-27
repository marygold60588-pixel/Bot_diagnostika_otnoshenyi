from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.filters import BaseFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models import User
from app.handlers.engagement import is_feedback_collecting
from app.services.analytics import AnalyticsService
from app.services.map import MapService
from app.services.opory import OporyService
from app.services.scoring import ScoringService
from app.services.screens import ScreenRenderer
from app.services.user import UserService
from app.states.test import TestStates
from app.texts.test import TEST_ORDER, TEST_QUESTIONS

logger = logging.getLogger(__name__)
router = Router(name="test")


class T08TextFilter(BaseFilter):
    """Accept T08 text by user.state, even if MemoryStorage FSM was lost."""

    async def __call__(self, message: Message, user: User, state: FSMContext) -> bool:
        text = (message.text or "").strip()
        if not text or text.startswith("/"):
            return False
        current = await state.get_state()
        if is_feedback_collecting(current):
            return False
        if user.state == "T08":
            return True
        return current == TestStates.waiting_t08


async def activate_t08_fsm(user: User, state: FSMContext | None) -> None:
    if state is None or user.state != "T08":
        return
    await state.set_state(TestStates.waiting_t08)


@router.callback_query(F.data.startswith("test:answer:"))
async def cb_test_answer(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext,
) -> None:
    await callback.answer()
    _, _, question_id, value = callback.data.split(":", 3)

    await UserService.save_answer(session, user, question_id, value=value)
    await OporyService.award_once_per_question(session, user, question_id)
    await AnalyticsService.track(
        session,
        user,
        "test_step",
        {"question_id": question_id, "value": value},
    )

    if question_id == "T08":
        await MapService.unlock_fragment(session, user, 2)

    next_q = ScreenRenderer.next_question(question_id)
    if next_q is None:
        await MapService.unlock_fragment(session, user, 3)
        scenario = await ScoringService.finalize_test(session, user)
        await ScreenRenderer.render(
            callback.message,
            session,
            user,
            settings,
            f"R00_result_{scenario}",
        )
        await state.clear()
        return

    await ScreenRenderer.render(callback.message, session, user, settings, next_q)
    if next_q == "T08":
        await state.set_state(TestStates.waiting_t08)
    else:
        await state.clear()


@router.callback_query(F.data.startswith("test:back:"))
async def cb_test_back(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext,
) -> None:
    await callback.answer()
    _, _, question_id = callback.data.split(":", 2)
    prev_q = ScreenRenderer.prev_question(question_id)
    if prev_q:
        await ScreenRenderer.render(callback.message, session, user, settings, prev_q)
        if prev_q == "T08":
            await state.set_state(TestStates.waiting_t08)
        else:
            await state.clear()


@router.callback_query(F.data == "test:skip:T08")
async def cb_skip_t08(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext,
) -> None:
    await callback.answer()
    await UserService.save_answer(session, user, "T08", text_value="")
    await OporyService.award_once_per_question(session, user, "T08")
    await state.clear()
    await ScreenRenderer.render(callback.message, session, user, settings, "T09")


@router.callback_query(F.data == "test:continue")
async def cb_continue_test(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext,
) -> None:
    await callback.answer()
    if user.state.startswith("T") and user.state in TEST_QUESTIONS:
        screen = user.state
    else:
        answers = await ScoringService.get_answers_map(session, user.id)
        screen = "T01"
        for q in TEST_ORDER:
            if q not in answers:
                screen = q
                break
    await ScreenRenderer.render(callback.message, session, user, settings, screen)
    if screen == "T08":
        await state.set_state(TestStates.waiting_t08)


@router.message(F.text)
async def msg_t08_text(
    message: Message,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext,
) -> None:
    fsm_state = await state.get_state()
    text = (message.text or "").strip()[:1000]
    logger.info(
        "[T08_DEBUG] handler=msg_t08_text telegram_id=%s user_id=%s user.state=%s fsm=%s text=%r",
        user.telegram_id,
        user.id,
        user.state,
        fsm_state,
        text,
    )
    if not await T08TextFilter()(message, user, state):
        return
    await UserService.save_answer(session, user, "T08", text_value=text)
    await OporyService.award_once_per_question(session, user, "T08")
    await OporyService.award(session, user, 4, "reflection_text")
    await MapService.unlock_fragment(session, user, 2)
    await AnalyticsService.track(session, user, "test_step", {"question_id": "T08", "text": True})
    await state.clear()
    await ScreenRenderer.render(message, session, user, settings, "T09")
