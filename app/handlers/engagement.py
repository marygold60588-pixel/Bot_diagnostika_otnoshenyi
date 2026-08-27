from datetime import datetime, timezone

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models import User
from app.keyboards.free import (
    kb_contact_remove,
    kb_daily_obs,
    kb_feedback_contact,
    kb_feedback_continue,
    kb_feedback_go_f40,
    kb_feedback_phone_share,
    kb_feedback_rating,
    kb_map,
    kb_map_back,
    kb_p01,
    kb_p01_choice,
    kb_p01_continue,
    kb_paid_preview,
)
from app.services.achievement import AchievementService
from app.services.analytics import AnalyticsService, EngagementEvent
from app.services.daily import DailyService
from app.services.feedback import FeedbackService
from app.services.home import HomeService
from app.services.map import MapService
from app.services.media import MediaService
from app.services.opory import OporyService
from app.services.otklik import OtklikService
from app.services.payment import PaymentService
from app.services.quest import QuestService
from app.services.s2 import S2Service
from app.services.screens import ScreenRenderer
from app.states.daily import DailyStates
from app.states.other import FeedbackStates
from app.texts.free import PAID_STUB
from app.texts.s25 import (
    CONTACT_LATER,
    CONTACT_SAVED,
    CONTACT_SKIPPED,
    FB_CONTACT_ASK,
    FB_CONTACT_SKIP,
    FB_PHONE_INVALID,
    FB_PHONE_PROMPT,
    FB_Q1,
    FB_Q2,
    FB_Q3,
    FB_Q4,
    FB_Q5,
    FB_SAVED,
    P01_CHOICE_OPTIONS,
    P01_CHOICE_PROMPT,
    P01_CHOICE_REPLIES,
    P01_CONTINUE,
    P01_MECHANISM_NOTICE,
    P01_WRITE_PROMPT,
    PAID_PREVIEW,
    build_p01_saved,
    render_paid_path,
)

router = Router(name="free")

_FEEDBACK_COLLECTING = {
    FeedbackStates.waiting_useful,
    FeedbackStates.waiting_improve,
    FeedbackStates.waiting_contact,
    FeedbackStates.waiting_phone,
}


async def activate_feedback_fsm(user: User, state: FSMContext | None) -> None:
    if state is None or user.state != "F25_feedback":
        return
    if await state.get_state() is None:
        await state.set_state(FeedbackStates.waiting_useful)


def is_feedback_collecting(state_name) -> bool:
    return state_name in _FEEDBACK_COLLECTING


@router.callback_query(F.data == "free:f00")
async def cb_f00(callback: CallbackQuery, session: AsyncSession, user: User, settings: Settings) -> None:
    await callback.answer()
    await ScreenRenderer.render(callback.message, session, user, settings, "F00_welcome")


@router.callback_query(F.data == "free:f00b")
async def cb_f00b(callback: CallbackQuery) -> None:
    await callback.answer()
    from app.keyboards.free import kb_f00b
    from app.texts.free import F00B_SCENARIO

    await callback.message.edit_text(F00B_SCENARIO, reply_markup=kb_f00b(), parse_mode="Markdown")


@router.callback_query(F.data == "free:f01")
async def cb_f01(callback: CallbackQuery, session: AsyncSession, user: User, settings: Settings) -> None:
    await callback.answer()
    await ScreenRenderer.render(callback.message, session, user, settings, "F01_value")


@router.callback_query(F.data == "free:f02")
async def cb_f02(callback: CallbackQuery, session: AsyncSession, user: User, settings: Settings) -> None:
    await callback.answer()
    await ScreenRenderer.render(callback.message, session, user, settings, "F02_consent")


@router.callback_query(F.data == "free:privacy")
async def cb_privacy(callback: CallbackQuery) -> None:
    await callback.answer()
    from app.keyboards.free import kb_privacy
    from app.texts.privacy import PRIVACY_PARTS

    last = len(PRIVACY_PARTS) - 1
    for index, part in enumerate(PRIVACY_PARTS):
        await MediaService.send_text(
            callback.message,
            part,
            reply_markup=kb_privacy() if index == last else None,
            parse_mode="Markdown",
        )


@router.callback_query(F.data == "free:consent")
async def cb_consent(callback: CallbackQuery, session: AsyncSession, user: User, settings: Settings) -> None:
    await callback.answer()
    user.consent_at = datetime.now(timezone.utc)
    user.funnel_status = "engaged"
    await AnalyticsService.track(session, user, "consent_given", {})
    await ScreenRenderer.render(callback.message, session, user, settings, "T01")


@router.callback_query(F.data == "free:materials_stub")
async def cb_materials_stub(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
) -> None:
    await callback.answer()
    await ScreenRenderer.render(callback.message, session, user, settings, "F10_guide")


@router.callback_query(F.data == "home:show")
async def cb_home(callback: CallbackQuery, session: AsyncSession, user: User, settings: Settings) -> None:
    await callback.answer()
    if user.consent_at is None:
        await MediaService.send_text(callback.message, "Главный экран откроется после согласия.")
        return
    await ScreenRenderer.render(callback.message, session, user, settings, "H00_home")


@router.callback_query(F.data == "map:view")
async def cb_map_view(callback: CallbackQuery, session: AsyncSession, user: User) -> None:
    await callback.answer()
    gam = await OporyService.ensure_gamification(session, user)
    text = MapService.render_map_preview(gam, user.scenario_type)
    fragments = gam.map_fragments or {}
    await MediaService.send_text(callback.message, 
        text,
        reply_markup=kb_map(fragment_7_open=bool(fragments.get("7"))),
        parse_mode="Markdown",
    )


@router.callback_query(F.data == "map:paid_preview")
async def cb_map_paid_preview(callback: CallbackQuery) -> None:
    await callback.answer()
    await MediaService.send_text(callback.message, PAID_PREVIEW, reply_markup=kb_paid_preview())


@router.callback_query(F.data == "paid:continue")
async def cb_paid_continue(callback: CallbackQuery) -> None:
    await callback.answer()
    await MediaService.send_text(callback.message, PAID_STUB)


@router.callback_query(F.data == "f20:continue")
async def cb_f20_continue(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext,
) -> None:
    await callback.answer()
    if await FeedbackService.has_for_user(session, user):
        await ScreenRenderer.render(callback.message, session, user, settings, "F40_offer")
        return
    await ScreenRenderer.render(callback.message, session, user, settings, "F25_feedback")
    await activate_feedback_fsm(user, state)


@router.callback_query(F.data == "f40:pay")
async def cb_f40_pay(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
) -> None:
    await callback.answer()
    payment = await PaymentService.create_checkout(session, user, settings)
    await MediaService.send_text(callback.message, f"Платёж подготовлен на {payment.amount} ₽.")
    await MediaService.send_text(callback.message, PAID_STUB, parse_mode="Markdown")


@router.callback_query(F.data == "p00:continue")
async def cb_p00_continue(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
) -> None:
    await callback.answer()
    await ScreenRenderer.render(callback.message, session, user, settings, "P01_start")


@router.callback_query(F.data == "p01:notice")
async def cb_p01_notice(callback: CallbackQuery) -> None:
    await callback.answer()
    await MediaService.send_text(callback.message, 
        P01_CHOICE_PROMPT,
        reply_markup=kb_p01_choice(),
        parse_mode="Markdown",
    )


@router.callback_query(F.data.startswith("p01:pick:"))
async def cb_p01_pick(callback: CallbackQuery, session: AsyncSession, user: User) -> None:
    await callback.answer()
    key = callback.data.rsplit(":", 1)[-1]
    if key not in P01_CHOICE_OPTIONS:
        return
    meta = dict(user.state_meta or {})
    meta["p01_choice"] = key
    user.state_meta = meta
    await OtklikService.send(callback.message, "opory")
    reply = P01_CHOICE_REPLIES[key]
    await MediaService.send_text(callback.message, 
        f"{reply}\n\n{P01_MECHANISM_NOTICE}",
        reply_markup=kb_p01(),
        parse_mode="Markdown",
    )


@router.callback_query(F.data == "p01:observe")
async def cb_p01_observe(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await state.set_state(DailyStates.waiting_p01_note)
    await MediaService.send_text(callback.message, P01_WRITE_PROMPT)


@router.message(DailyStates.waiting_p01_note, F.text)
async def msg_p01_note(
    message: Message,
    session: AsyncSession,
    user: User,
    state: FSMContext,
) -> None:
    current = await state.get_state()
    if current in _FEEDBACK_COLLECTING:
        return
    text = (message.text or "").strip()
    if not text:
        await state.set_state(DailyStates.waiting_p01_note)
        await MediaService.send_text(message, P01_WRITE_PROMPT)
        return
    await DailyService.save_module_note(session, user, "p01", text)
    await OtklikService.send(message, "exercise_complete")
    await AchievementService.unlock(session, user, "ACH_P01")
    await OporyService.award_once(session, user, 5, "p01_observation")
    await state.clear()
    await MediaService.send_text(message, 
        build_p01_saved(text),
        reply_markup=kb_p01_continue(),
        parse_mode="Markdown",
    )


@router.callback_query(F.data == "p01:continue")
async def cb_p01_continue(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
) -> None:
    await callback.answer()
    await MediaService.send_text(callback.message, 
        P01_CONTINUE.format(paid_path=render_paid_path(understood=True, stacked=True)),
        parse_mode="Markdown",
    )
    await EngagementEvent.emit(
        session,
        user,
        EngagementEvent.MODULE_COMPLETED,
        {"module": 1},
    )


@router.message(FeedbackStates.waiting_phone, F.contact)
async def msg_fb_phone_contact(
    message: Message,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext,
) -> None:
    phone = (message.contact.phone_number or "").strip()
    parsed = FeedbackService.parse_phone(phone) or phone
    if not parsed:
        await MediaService.send_text(
            message,
            FB_PHONE_INVALID,
            reply_markup=kb_feedback_phone_share(),
        )
        return
        _store_phone(user, parsed)
    await _finish_feedback(message, session, user, settings, state, phone=parsed, open_f40=True)


@router.message(F.contact)
async def msg_contact(
    message: Message,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext,
) -> None:
    if await state.get_state() in _FEEDBACK_COLLECTING:
        if await state.get_state() == FeedbackStates.waiting_phone:
            await msg_fb_phone_contact(message, session, user, settings, state)
        return
    phone = (message.contact.phone_number or "").strip()
    if not phone:
        return
    _store_phone(user, phone)
    await MediaService.send_text(message, CONTACT_SAVED, reply_markup=kb_contact_remove())


@router.message(F.text == CONTACT_LATER)
async def msg_contact_later(message: Message, state: FSMContext) -> None:
    if await state.get_state() is not None:
        return
    await MediaService.send_text(message, CONTACT_SKIPPED, reply_markup=kb_contact_remove())


@router.callback_query(F.data == "fb:start")
async def cb_fb_start(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await state.set_state(FeedbackStates.waiting_useful)
    await MediaService.send_text(callback.message, FB_Q1)


@router.message(FeedbackStates.waiting_useful, F.text)
async def msg_fb_useful(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()[:1000]
    if not text:
        await MediaService.send_text(message, FB_Q1)
        return
    await state.update_data(useful=text)
    await state.set_state(FeedbackStates.waiting_improve)
    await MediaService.send_text(message, FB_Q2)


@router.message(FeedbackStates.waiting_improve, F.text)
async def msg_fb_improve(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()[:1000]
    if not text:
        await MediaService.send_text(message, FB_Q2)
        return
    await state.update_data(improve=text)
    await MediaService.send_text(message, FB_Q3, reply_markup=kb_feedback_continue())


@router.callback_query(F.data.startswith("fb:cont:"))
async def cb_fb_continue(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    intent = callback.data.rsplit(":", 1)[-1]
    if intent not in {"yes", "think", "no"}:
        return
    await state.update_data(continue_intent=intent)
    await MediaService.send_text(callback.message, FB_Q4, reply_markup=kb_feedback_rating())


@router.callback_query(F.data.startswith("fb:rate:"))
async def cb_fb_rate(
    callback: CallbackQuery,
    state: FSMContext,
) -> None:
    await callback.answer()
    raw = callback.data.rsplit(":", 1)[-1]
    if raw not in {"1", "2", "3", "4", "5"}:
        return
    data = await state.get_data()
    useful = str(data.get("useful") or "").strip()
    improve = str(data.get("improve") or "").strip()
    intent = str(data.get("continue_intent") or "")
    if not useful or not improve or intent not in {"yes", "think", "no"}:
        await MediaService.send_text(callback.message, FB_Q1)
        await state.set_state(FeedbackStates.waiting_useful)
        return
    await state.update_data(rating=int(raw))
    await state.set_state(FeedbackStates.waiting_contact)
    await MediaService.send_text(
        callback.message,
        FB_Q5,
        reply_markup=kb_feedback_contact(),
    )


@router.callback_query(F.data == "fb:phone:ask")
async def cb_fb_phone_ask(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await state.set_state(FeedbackStates.waiting_phone)
    await MediaService.send_text(
        callback.message,
        FB_PHONE_PROMPT,
        reply_markup=kb_feedback_phone_share(),
    )


@router.callback_query(F.data == "fb:phone:skip")
async def cb_fb_phone_skip(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext,
) -> None:
    await callback.answer()
    await _finish_feedback(
        callback.message,
        session,
        user,
        settings,
        state,
        phone=None,
        open_f40=False,
    )


@router.message(FeedbackStates.waiting_phone, F.text)
async def msg_fb_phone_text(
    message: Message,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext,
) -> None:
    text = (message.text or "").strip()
    if text in {FB_CONTACT_SKIP, FB_CONTACT_ASK}:
        if text == FB_CONTACT_SKIP:
            await _finish_feedback(
                message, session, user, settings, state, phone=None, open_f40=False
            )
        else:
            await MediaService.send_text(
                message,
                FB_PHONE_PROMPT,
                reply_markup=kb_feedback_phone_share(),
            )
        return
    parsed = FeedbackService.parse_phone(text)
    if not parsed:
        await MediaService.send_text(
            message,
            FB_PHONE_INVALID,
            reply_markup=kb_feedback_phone_share(),
        )
        return
        _store_phone(user, parsed)
    await _finish_feedback(message, session, user, settings, state, phone=parsed, open_f40=True)


@router.message(FeedbackStates.waiting_contact, F.text == FB_CONTACT_SKIP)
async def msg_fb_contact_skip(
    message: Message,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext,
) -> None:
    await _finish_feedback(message, session, user, settings, state, phone=None, open_f40=False)


@router.callback_query(F.data == "fb:go_f40")
async def cb_fb_go_f40(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext,
) -> None:
    await callback.answer()
    await state.clear()
    await ScreenRenderer.render(callback.message, session, user, settings, "F40_offer")


def _store_phone(user: User, phone: str) -> None:
    meta = dict(user.state_meta or {})
    meta["phone"] = phone
    user.state_meta = meta


async def _finish_feedback(
    message: Message,
    session: AsyncSession,
    user: User,
    settings: Settings,
    state: FSMContext,
    *,
    phone: str | None,
    open_f40: bool,
) -> None:
    data = await state.get_data()
    useful = str(data.get("useful") or "").strip()
    improve = str(data.get("improve") or "").strip()
    intent = str(data.get("continue_intent") or "")
    rating = data.get("rating")
    if not useful or not improve or intent not in {"yes", "think", "no"} or rating not in {1, 2, 3, 4, 5}:
        await state.set_state(FeedbackStates.waiting_useful)
        await MediaService.send_text(message, FB_Q1)
        return
    await FeedbackService.save(
        session,
        user,
        useful=useful,
        improve=improve,
        continue_intent=intent,
        rating=int(rating),
        phone=phone,
    )
    await state.clear()
    if open_f40:
        await MediaService.send_text(message, FB_SAVED, reply_markup=kb_contact_remove())
        await ScreenRenderer.render(message, session, user, settings, "F40_offer")
        return
    await MediaService.send_text(message, FB_SAVED, reply_markup=kb_feedback_go_f40())


@router.callback_query(F.data == "daily:obs")
async def cb_daily_obs(callback: CallbackQuery, session: AsyncSession, user: User) -> None:
    await callback.answer()
    text = await DailyService.show_observation(session, user)
    await MediaService.send_text(callback.message, text, reply_markup=kb_daily_obs(), parse_mode="Markdown")


@router.callback_query(F.data == "daily:task")
async def cb_daily_task(callback: CallbackQuery, session: AsyncSession, user: User) -> None:
    await callback.answer()
    text = await DailyService.show_observation(session, user)
    await MediaService.send_text(callback.message, text, reply_markup=kb_daily_obs(), parse_mode="Markdown")


@router.callback_query(F.data == "quest:offer")
async def cb_quest_offer(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
) -> None:
    await callback.answer()
    await QuestService.show_offer(session, user)
    screen = S2Service.resume_or_start(user)
    await ScreenRenderer.render(callback.message, session, user, settings, screen)


@router.callback_query(F.data == "quest:start")
async def cb_quest_start(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    settings: Settings,
) -> None:
    await callback.answer()
    await QuestService.start_quest_stub(session, user)
    screen = S2Service.meeting_entry(user)
    await ScreenRenderer.render(callback.message, session, user, settings, screen)
