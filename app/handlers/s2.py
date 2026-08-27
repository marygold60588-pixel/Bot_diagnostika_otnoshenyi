from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import BaseFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models import User
from app.keyboards.free import kb_map_back
from app.services.daily import DailyService
from app.services.media import MediaService
from app.handlers.engagement import is_feedback_collecting
from app.services.otklik import OtklikService
from app.services.s2 import S2Service
from app.services.screens import ScreenRenderer
from app.states.daily import DailyStates
from app.states.other import OtherStates
from app.texts.s2 import (
    DAILY_SKIP_CONFIRM,
    DAILY_WRITE_PROMPT,
    EXERCISE_EMPTY_SELECTION,
    EXERCISE_OTHER_SAVED,
    EXERCISE_QUESTIONS,
    build_exercise_insight,
)
from app.texts.s25 import OTHER_PROMPT, build_s2_conclusion

router = Router(name="s2")


def _is_f13_insight_state(user: User) -> bool:
    return user.state in {"F13_done", "F13_meeting"}


class F13InsightTextFilter(BaseFilter):
    """Catch the insight phrase on F13, even if FSM was lost or the button click did not persist."""

    async def __call__(self, message: Message, user: User, state: FSMContext) -> bool:
        text = (message.text or "").strip()
        if not text or text.startswith("/"):
            return False
        if not _is_f13_insight_state(user):
            return False
        current = await state.get_state()
        if is_feedback_collecting(current):
            return False
        return True


async def activate_insight_fsm(user: User, state: FSMContext | None) -> None:
    if state is None or user.state != "F13_done":
        return
    await state.set_state(DailyStates.waiting_note)


async def _safe_callback_answer(callback: CallbackQuery) -> None:
    try:
        await callback.answer()
    except TelegramAPIError:
        return


async def save_insight_and_go_f20(
    message: Message,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext,
) -> None:
    if not (user.state_meta or {}).get("meeting_completed"):
        await S2Service.complete_meeting(session, user)
        user.state = "F13_done"
    note = message.text or ""
    await DailyService.save_note(session, user, note)
    await state.clear()
    e01 = await S2Service.get_exercise_selection(session, user, 1)
    e02 = await S2Service.get_exercise_selection(session, user, 2)
    t08 = None
    from app.services.scoring import ScoringService

    answers = await ScoringService.get_answers_map(session, user.id)
    t08_raw = (answers.get("T08") or "").strip()
    if t08_raw:
        t08 = t08_raw
    conclusion = build_s2_conclusion(
        user.scenario_type,
        e01,
        e02,
        note,
        t08=t08,
    )
    await MediaService.send_text(message, conclusion, parse_mode="Markdown")
    await ScreenRenderer.render(message, session, user, settings, "F20_bridge")


@router.callback_query(F.data == "s2:guide")
async def cb_s2_guide(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
) -> None:
    await callback.answer()
    await ScreenRenderer.render(callback.message, session, user, settings, "F10_guide")


@router.callback_query(F.data == "s2:ex_intro")
async def cb_s2_ex_intro(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
) -> None:
    await callback.answer()
    await ScreenRenderer.render(callback.message, session, user, settings, "F11_intro")


@router.callback_query(F.data == "s2:ex_start")
async def cb_s2_ex_start(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
) -> None:
    await callback.answer()
    await ScreenRenderer.render(callback.message, session, user, settings, "F11_q1")


@router.callback_query(F.data.startswith("s2:ex:done:"))
async def cb_s2_ex_done(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext | None = None,
) -> None:
    question_n = int(callback.data.rsplit(":", 1)[-1])
    if not S2Service.is_multi_question(question_n):
        await callback.answer()
        return
    pending = S2Service.get_pending_selection(user, question_n)
    if not pending["keys"]:
        await callback.answer(EXERCISE_EMPTY_SELECTION, show_alert=True)
        return
    if state is not None:
        await state.clear()
    await callback.answer()
    await S2Service.save_exercise_selection(
        session,
        user,
        question_n,
        pending["keys"],
        pending["other"],
    )
    insight = build_exercise_insight(question_n, pending["keys"], pending["other"])
    if insight:
        await MediaService.send_text(callback.message, insight)
    await _continue_exercise(callback.message, session, user, settings, question_n)


@router.callback_query(F.data.startswith("s2:ex:"))
async def cb_s2_ex_answer(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext | None = None,
) -> None:
    parts = callback.data.split(":")
    if len(parts) < 4 or parts[2] == "done":
        await callback.answer()
        return
    _, _, number, value = parts[0], parts[1], parts[2], parts[3]
    question_n = int(number)
    if question_n not in EXERCISE_QUESTIONS:
        await callback.answer()
        return
    options = EXERCISE_QUESTIONS[question_n]["options"]
    if value not in options:
        await callback.answer()
        return
    if not S2Service.is_multi_question(question_n):
        await callback.answer()
        if S2Service.is_other_option(options[value]):
            if state is None:
                return
            await state.set_state(OtherStates.waiting_text)
            await state.update_data(question_n=question_n, option_key=value)
            await MediaService.send_text(callback.message, OTHER_PROMPT)
            return
        await S2Service.save_exercise_answer(session, user, question_n, value)
        await _continue_exercise(callback.message, session, user, settings, question_n)
        return

    if S2Service.is_other_option(options[value]):
        pending = S2Service.get_pending_selection(user, question_n)
        if value in pending["keys"]:
            S2Service.toggle_pending_key(user, question_n, value)
            await callback.answer()
            await _refresh_exercise_keyboard(callback, user, question_n, options)
            return
        if state is None:
            await callback.answer()
            return
        await callback.answer()
        await state.set_state(OtherStates.waiting_text)
        await state.update_data(question_n=question_n, option_key=value)
        await MediaService.send_text(callback.message, OTHER_PROMPT)
        return

    S2Service.toggle_pending_key(user, question_n, value)
    await callback.answer()
    await _refresh_exercise_keyboard(callback, user, question_n, options)


async def _refresh_exercise_keyboard(
    callback: CallbackQuery,
    user: User,
    question_n: int,
    options: dict[str, str],
) -> None:
    from app.keyboards.free import kb_s2_exercise_question

    pending = S2Service.get_pending_selection(user, question_n)
    markup = kb_s2_exercise_question(question_n, options, selected=pending["keys"])
    message = callback.message
    if message is None:
        return
    try:
        await message.edit_reply_markup(reply_markup=markup)
    except (TelegramBadRequest, AttributeError):
        await MediaService.send_text(
            message,
            EXERCISE_QUESTIONS[question_n]["text"],
            reply_markup=markup,
        )


@router.message(F13InsightTextFilter())
async def msg_f13_insight(
    message: Message,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext,
) -> None:
    await save_insight_and_go_f20(message, session, user, settings, state)


@router.message(OtherStates.waiting_text, F.text)
async def msg_other_text(
    message: Message,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext,
) -> None:
    current = await state.get_state()
    if is_feedback_collecting(current):
        return
    if user.state == "T08":
        from app.handlers.test import msg_t08_text

        await msg_t08_text(message, session, user, settings, state)
        return
    if _is_f13_insight_state(user):
        await save_insight_and_go_f20(message, session, user, settings, state)
        return
    data = await state.get_data()
    question_n = int(data.get("question_n") or 0)
    option_key = str(data.get("option_key") or "")
    await state.clear()
    if question_n not in EXERCISE_QUESTIONS:
        return
    text = (message.text or "").strip()[:1000]
    if not text:
        await state.set_state(OtherStates.waiting_text)
        await state.update_data(question_n=question_n, option_key=option_key)
        await MediaService.send_text(message, OTHER_PROMPT)
        return
    if S2Service.is_multi_question(question_n):
        S2Service.add_pending_other(user, question_n, option_key, text)
        await ScreenRenderer.render(
            message,
            session,
            user,
            settings,
            f"F11_q{question_n}",
        )
        await MediaService.send_text(message, EXERCISE_OTHER_SAVED)
        return
    await S2Service.save_exercise_answer(
        session,
        user,
        question_n,
        option_key,
        text_value=text,
    )
    await _continue_exercise(message, session, user, settings, question_n)


async def _continue_exercise(
    message: Message,
    session: AsyncSession,
    user: User,
    settings: Settings,
    question_n: int,
) -> None:
    if question_n < S2Service.EXERCISE_PATH_LAST:
        await ScreenRenderer.render(
            message,
            session,
            user,
            settings,
            f"F11_q{question_n + 1}",
        )
        return
    await ScreenRenderer.render(message, session, user, settings, "F11_finale")


@router.callback_query(F.data == "s2:meeting")
async def cb_s2_meeting(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext | None = None,
) -> None:
    await callback.answer()
    screen = S2Service.meeting_entry(user)
    await ScreenRenderer.render(callback.message, session, user, settings, screen)
    await activate_insight_fsm(user, state)


@router.callback_query(F.data == "s2:noticed")
async def cb_s2_noticed(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext | None = None,
) -> None:
    await _safe_callback_answer(callback)
    first = await S2Service.complete_meeting(session, user)
    message = callback.message
    if message is None:
        user.state = "F13_done"
        await activate_insight_fsm(user, state)
        return
    try:
        if first:
            await OtklikService.send(message, "meeting")
        await ScreenRenderer.render(message, session, user, settings, "F13_done")
    except TelegramAPIError:
        user.state = "F13_done"
    await activate_insight_fsm(user, state)


@router.callback_query(F.data == "s2:notes")
async def cb_s2_notes(callback: CallbackQuery, session: AsyncSession, user: User) -> None:
    await callback.answer()
    text = await DailyService.list_notes(session, user)
    await MediaService.send_text(callback.message, text, reply_markup=kb_map_back(), parse_mode="Markdown")


@router.callback_query(F.data == "daily:write")
async def cb_daily_write(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await state.set_state(DailyStates.waiting_note)
    await MediaService.send_text(callback.message, DAILY_WRITE_PROMPT)


@router.callback_query(F.data == "daily:skip")
async def cb_daily_skip(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext,
) -> None:
    await callback.answer()
    nxt = S2Service.after_observation_screen(user)
    await state.clear()
    if nxt == "F20_bridge":
        await ScreenRenderer.render(callback.message, session, user, settings, nxt)
        return
    await DailyService.skip_today(session, user)
    await MediaService.send_text(callback.message, DAILY_SKIP_CONFIRM)
    await ScreenRenderer.render(callback.message, session, user, settings, nxt)


@router.message(DailyStates.waiting_note, F.text)
async def msg_daily_note(
    message: Message,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext,
) -> None:
    current = await state.get_state()
    if is_feedback_collecting(current):
        return
    if user.state == "T08":
        from app.handlers.test import msg_t08_text

        await msg_t08_text(message, session, user, settings, state)
        return
    if _is_f13_insight_state(user):
        await save_insight_and_go_f20(message, session, user, settings, state)
        return
    saved = await DailyService.save_note(session, user, message.text or "")
    await state.clear()
    await MediaService.send_text(message, saved)
    nxt = S2Service.after_observation_screen(user)
    await ScreenRenderer.render(message, session, user, settings, nxt)
