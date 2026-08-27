import json

import pytest
from sqlalchemy import select

from app.handlers.s2 import cb_s2_ex_answer, cb_s2_ex_done, msg_other_text
from app.keyboards.free import kb_map, kb_paid_preview
from app.services.map import MAP_TITLES, MapService
from app.services.media import CONTACT_POINTS, MediaService
from app.services.opory import OporyService
from app.services.otklik import OtklikService
from app.services.s2 import S2Service
from app.services.scoring import ScoringService
from app.services.screens import ScreenRenderer
from app.services.user import UserService
from app.states.other import OtherStates
from app.texts.s25 import OTHER_PROMPT, PAID_CONTINUE_BUTTON, PAID_PREVIEW
from app.texts.test import TEST_ORDER


@pytest.mark.asyncio
async def test_other_saves_text_and_does_not_break_scoring(session, user):
    from app.db.models import TestAnswer as AnswerRow

    for qid in TEST_ORDER:
        if qid == "T08":
            await UserService.save_answer(session, user, qid, text_value="повтор")
        elif qid == "T03":
            await UserService.save_answer(session, user, qid, value="D")
        elif qid == "T09":
            await UserService.save_answer(session, user, qid, value="B")
        else:
            await UserService.save_answer(session, user, qid, value="A")
    without_other = ScoringService.calculate_scenario(
        await ScoringService.get_answers_map(session, user.id)
    )
    await S2Service.save_exercise_answer(
        session,
        user,
        1,
        "F",
        text_value="меня притянуло ощущение тайны",
    )

    result = await session.execute(
        select(AnswerRow).where(
            AnswerRow.user_id == user.id,
            AnswerRow.question_id == "E01",
        )
    )
    other = result.scalar_one()
    assert other.value == "F"
    payload = json.loads(other.text_value)
    assert payload["keys"] == ["F"]
    assert payload["other"] == "меня притянуло ощущение тайны"

    scenario = await ScoringService.finalize_test(session, user)
    assert scenario == without_other
    assert scenario == "unavailable"
    assert user.scenario_type == "unavailable"


@pytest.mark.asyncio
async def test_paid_preview_and_closed_fragment_seven(session, user):
    gam = await OporyService.ensure_gamification(session, user)
    preview = MapService.render_map_preview(gam, "earning")
    assert f"⑦ 🦪 {MAP_TITLES[7]}" in preview
    assert "Сценарий диагностики" not in preview
    markup = kb_map(fragment_7_open=False)
    data = [btn.callback_data for row in markup.inline_keyboard for btn in row]
    assert "map:paid_preview" in data
    paid_kb = kb_paid_preview()
    labels = [btn.text for row in paid_kb.inline_keyboard for btn in row]
    assert PAID_CONTINUE_BUTTON in labels
    assert "удерживает вас в нём" in PAID_PREVIEW


@pytest.mark.asyncio
async def test_otklik_and_media_placeholders():
    assert "🐚" in OtklikService.visual("exercise_complete") or "🦪" in OtklikService.visual(
        "exercise_complete"
    )
    assert OtklikService.sound_asset("meeting") is None
    assert MediaService.resolve_path("intro").name == "01_intro.mp4"
    assert MediaService.resolve_path("after_result").name == "02_role.mp4"
    assert MediaService.resolve_path("before_meeting").name == "03_before_meeting.mp4"
    assert CONTACT_POINTS["intro"]["kind"] == "video"
    assert CONTACT_POINTS["after_result"]["kind"] == "video"
    assert CONTACT_POINTS["before_meeting"]["kind"] == "video"
    assert MediaService.resolve_path("stage_transition") is None
    assert {"intro", "after_result", "before_meeting", "stage_transition"} <= set(CONTACT_POINTS)


@pytest.mark.asyncio
async def test_s25_repeat_opory_and_completed_meeting(session, user, settings):
    from app.services.screens import ScreenRenderer

    class FakeMessage:
        def __init__(self) -> None:
            self.sent: list[dict] = []

        async def answer(self, text, reply_markup=None, parse_mode=None, **kwargs):
            self.sent.append({"text": text, "markup": reply_markup})

    user.scenario_type = "earning"
    user.state = "H00_home"
    first = await S2Service.complete_exercise(session, user)
    second = await S2Service.complete_exercise(session, user)
    assert first is True
    assert second is False
    gam = await OporyService.ensure_gamification(session, user)
    after_ex = gam.opory_balance

    await S2Service.complete_meeting(session, user)
    await S2Service.complete_meeting(session, user)
    gam = await OporyService.ensure_gamification(session, user)
    assert gam.opory_balance == after_ex + 5
    assert UserService.resolve_resume_state(user) == "H00_home"
    assert S2Service.resume_or_start(user) == "F20_bridge"
    assert S2Service.meeting_entry(user) == "F13_done"

    msg = FakeMessage()
    await ScreenRenderer.render(msg, session, user, settings, "F13_meeting")
    assert "Сейчас ничего не нужно исправлять" not in msg.sent[-1]["text"]
    assert user.state == "F13_done"
    gam = await OporyService.ensure_gamification(session, user)
    assert gam.opory_balance == after_ex + 5


class FakeMessage:
    def __init__(self, text: str = "") -> None:
        self.text = text
        self.sent: list[dict] = []

    async def answer(self, text, reply_markup=None, parse_mode=None, **kwargs):
        self.sent.append({"text": text, "markup": reply_markup, "parse_mode": parse_mode})

    async def edit_reply_markup(self, reply_markup=None, **kwargs):
        if self.sent:
            self.sent[-1]["markup"] = reply_markup


class FakeCallback:
    def __init__(self, message: FakeMessage, data: str) -> None:
        self.message = message
        self.data = data

    async def answer(self, *args, **kwargs) -> None:
        return None


class FakeFSM:
    def __init__(self) -> None:
        self.state = None
        self.data: dict = {}

    async def set_state(self, state) -> None:
        self.state = state

    async def update_data(self, **kwargs) -> None:
        self.data.update(kwargs)

    async def get_data(self) -> dict:
        return dict(self.data)

    async def get_state(self):
        return self.state

    async def clear(self) -> None:
        self.state = None
        self.data = {}


@pytest.mark.asyncio
async def test_other_handler_saves_and_continues(session, user, settings):
    from app.db.models import TestAnswer as AnswerRow

    msg = FakeMessage()
    await ScreenRenderer.render(msg, session, user, settings, "F11_q1")
    state = FakeFSM()
    await cb_s2_ex_answer(
        FakeCallback(msg, "s2:ex:1:F"),
        session,
        user,
        settings,
        state=state,
    )
    assert state.state == OtherStates.waiting_text
    assert any(OTHER_PROMPT in item["text"] for item in msg.sent)

    typed = FakeMessage("меня притянуло ощущение тайны")
    await msg_other_text(typed, session, user, settings, state)
    pending = S2Service.get_pending_selection(user, 1)
    assert pending["keys"] == ["F"]
    assert pending["other"] == "меня притянуло ощущение тайны"
    assert user.state == "F11_q1"
    assert state.state is None

    await cb_s2_ex_done(FakeCallback(typed, "s2:ex:done:1"), session, user, settings)
    result = await session.execute(
        select(AnswerRow).where(
            AnswerRow.user_id == user.id,
            AnswerRow.question_id == "E01",
        )
    )
    other = result.scalar_one()
    assert other.value == "F"
    payload = json.loads(other.text_value)
    assert payload["keys"] == ["F"]
    assert payload["other"] == "меня притянуло ощущение тайны"
    assert user.state == "F11_q2"


@pytest.mark.asyncio
async def test_f20_to_f40_pay_prepares_checkout(session, user, settings):
    from app.db.models import Payment
    from app.handlers.engagement import cb_f20_continue, cb_f40_pay
    from app.texts.free import PAID_STUB
    from app.texts.s25 import F20_BRIDGE

    user.scenario_type = "earning"
    user.state_meta = {**user.state_meta, "meeting_completed": True}
    msg = FakeMessage()
    await ScreenRenderer.render(msg, session, user, settings, "F20_bridge")
    assert user.state == "F20_bridge"
    assert any(F20_BRIDGE[:20] in (item["text"] or "") for item in msg.sent)
    assert "f20:continue" in [
        btn.callback_data
        for item in msg.sent
        if item["markup"] and hasattr(item["markup"], "inline_keyboard")
        for row in item["markup"].inline_keyboard
        for btn in row
    ]
    assert "home:show" in [
        btn.callback_data
        for item in msg.sent
        if item["markup"] and hasattr(item["markup"], "inline_keyboard")
        for row in item["markup"].inline_keyboard
        for btn in row
    ]

    await cb_f20_continue(FakeCallback(msg, "f20:continue"), session, user, settings, FakeFSM())
    assert user.state == "F25_feedback"

    await ScreenRenderer.render(msg, session, user, settings, "F40_offer")
    assert user.state == "F40_offer"
    offer_text = msg.sent[-1]["text"]
    assert "увидеть" in offer_text.lower()
    assert "механизм" in offer_text.lower()
    assert "P01" not in offer_text
    buttons = [btn for row in msg.sent[-1]["markup"].inline_keyboard for btn in row]
    assert [btn.text for btn in buttons] == ["Продолжить в практикум", "Пока достаточно"]
    assert "f40:pay" in [btn.callback_data for btn in buttons]
    assert "home:show" in [btn.callback_data for btn in buttons]

    await cb_f40_pay(FakeCallback(msg, "f40:pay"), session, user, settings)
    assert user.funnel_status != "paid"
    assert user.paid_at is None
    assert any(PAID_STUB[:20] in (item["text"] or "") for item in msg.sent)
    result = await session.execute(select(Payment).where(Payment.user_id == user.id))
    payment = result.scalar_one()
    assert payment.status == "pending"
    assert payment.amount == settings.practicum_price


