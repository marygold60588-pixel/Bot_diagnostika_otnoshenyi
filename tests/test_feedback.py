import pytest
from sqlalchemy import select

from app.db.models import Event, Feedback
from app.handlers.engagement import (
    activate_feedback_fsm,
    cb_f20_continue,
    cb_fb_continue,
    cb_fb_go_f40,
    cb_fb_phone_ask,
    cb_fb_phone_skip,
    cb_fb_rate,
    msg_contact,
    msg_fb_improve,
    msg_fb_phone_text,
    msg_fb_useful,
    msg_p01_note,
)
from app.handlers.start import cmd_start
from app.services.analytics import EngagementEvent
from app.services.daily import DailyService
from app.services.map import MapService
from app.services.screens import ScreenRenderer
from app.states.daily import DailyStates
from app.states.other import FeedbackStates
from app.texts.s25 import FB_INTRO, FB_PHONE_INVALID, FB_PHONE_PROMPT, FB_Q1, FB_Q2, FB_Q5, FB_SAVED


class FakeMessage:
    def __init__(self, text: str = "", contact=None) -> None:
        self.text = text
        self.contact = contact
        self.sent: list[dict] = []

    async def answer(self, text, reply_markup=None, parse_mode=None, **kwargs):
        self.sent.append({"text": text, "markup": reply_markup, "parse_mode": parse_mode})


class FakeCallback:
    def __init__(self, message: FakeMessage, data: str) -> None:
        self.message = message
        self.data = data

    async def answer(self) -> None:
        return None


class FakeFSM:
    def __init__(self) -> None:
        self.state = None
        self.data: dict = {}

    async def set_state(self, state) -> None:
        self.state = state

    async def update_data(self, **kwargs) -> None:
        self.data.update(kwargs)

    async def get_state(self):
        return self.state

    async def get_data(self) -> dict:
        return dict(self.data)

    async def clear(self) -> None:
        self.state = None
        self.data = {}


class FakeContact:
    def __init__(self, phone: str) -> None:
        self.phone_number = phone


def _callback_data(markup) -> list[str]:
    if markup is None or getattr(markup, "inline_keyboard", None) is None:
        return []
    return [btn.callback_data for row in markup.inline_keyboard for btn in row]


async def _reach_q5(fsm):
    q1 = FakeMessage("откликнулось про знакомое чувство")
    await msg_fb_useful(q1, fsm)
    q2 = FakeMessage("хотелось меньше текста в начале")
    await msg_fb_improve(q2, fsm)
    await cb_fb_continue(FakeCallback(q2, "fb:cont:yes"), fsm)
    await cb_fb_rate(FakeCallback(q2, "fb:rate:5"), fsm)
    assert fsm.state == FeedbackStates.waiting_contact
    assert q2.sent[-1]["text"] == FB_Q5
    assert "fb:phone:ask" in _callback_data(q2.sent[-1]["markup"])
    return q2


@pytest.mark.asyncio
async def test_feedback_after_f20_saves_row_then_opens_f40(session, user, settings):
    user.scenario_type = "earning"
    user.username = "tester"
    user.first_name = "Анна"
    user.state_meta = {**user.state_meta, "meeting_completed": True}
    fsm = FakeFSM()
    msg = FakeMessage()

    await ScreenRenderer.render(msg, session, user, settings, "F20_bridge")
    assert user.state == "F20_bridge"
    await cb_f20_continue(FakeCallback(msg, "f20:continue"), session, user, settings, fsm)
    await activate_feedback_fsm(user, fsm)
    assert user.state == "F25_feedback"
    assert fsm.state == FeedbackStates.waiting_useful
    assert any(FB_INTRO[:20] in (item["text"] or "") for item in msg.sent)
    assert msg.sent[-1]["text"] == FB_Q1
    assert "fb:start" not in _callback_data(msg.sent[-1]["markup"])

    q2 = await _reach_q5(fsm)
    await cb_fb_phone_skip(FakeCallback(q2, "fb:phone:skip"), session, user, settings, fsm)
    assert fsm.state is None
    assert user.state == "F25_feedback"
    assert q2.sent[-1]["text"] == FB_SAVED
    await cb_fb_go_f40(FakeCallback(q2, "fb:go_f40"), session, user, settings, fsm)
    assert user.state == "F40_offer"

    result = await session.execute(select(Feedback).where(Feedback.user_id == user.id))
    row = result.scalar_one()
    assert row.username == "tester"
    assert row.first_name == "Анна"
    assert row.phone is None
    assert row.free_completed is True
    assert row.useful == "откликнулось про знакомое чувство"
    assert row.improve == "хотелось меньше текста в начале"
    assert row.continue_intent == "yes"
    assert row.rating == 5
    assert row.bot_state == "F25_feedback"

    await cb_f20_continue(FakeCallback(msg, "f20:continue"), session, user, settings, fsm)
    assert user.state == "F40_offer"


@pytest.mark.asyncio
async def test_new_user_free_path_opens_f25_then_f40(session, user, settings):
    from datetime import datetime, timezone

    from app.handlers.s2 import cb_daily_skip
    from app.texts.s25 import F13_DONE, F20_BRIDGE, F40_OFFER

    user.funnel_status = "diagnosed"
    user.scenario_type = "earning"
    user.consent_at = datetime.now(timezone.utc)
    user.username = "newtester"
    user.first_name = "Мария"
    user.state_meta = {**user.state_meta, "meeting_completed": True}
    fsm = FakeFSM()
    msg = FakeMessage()

    await ScreenRenderer.render(msg, session, user, settings, "F13_done")
    assert user.state == "F13_done"
    texts = [item["text"] for item in msg.sent]
    assert any(F13_DONE[:20] in (text or "") for text in texts)
    await cb_daily_skip(FakeCallback(msg, "daily:skip"), session, user, settings, fsm)
    assert user.state == "F20_bridge"
    assert any(F20_BRIDGE[:20] in (item["text"] or "") for item in msg.sent)

    await cb_f20_continue(FakeCallback(msg, "f20:continue"), session, user, settings, fsm)
    await activate_feedback_fsm(user, fsm)
    assert user.state == "F25_feedback"
    assert msg.sent[-1]["text"] == FB_Q1
    assert fsm.state == FeedbackStates.waiting_useful

    await cmd_start(FakeMessage(), session, user, settings, user_created=False, state=fsm)
    assert user.state == "F25_feedback"
    assert fsm.state == FeedbackStates.waiting_useful

    q2 = await _reach_q5(fsm)
    await cb_fb_phone_skip(FakeCallback(q2, "fb:phone:skip"), session, user, settings, fsm)
    await cb_fb_go_f40(FakeCallback(q2, "fb:go_f40"), session, user, settings, fsm)
    assert user.state == "F40_offer"
    assert any(F40_OFFER[:20] in (item["text"] or "") for item in q2.sent)
    result = await session.execute(select(Feedback).where(Feedback.user_id == user.id))
    assert result.scalar_one().user_id == user.id


@pytest.mark.asyncio
async def test_feedback_phone_text_saves_then_opens_f40(session, user, settings):
    user.scenario_type = "earning"
    user.state_meta = {**user.state_meta, "meeting_completed": True}
    fsm = FakeFSM()
    start = FakeMessage()
    await ScreenRenderer.render(start, session, user, settings, "F20_bridge")
    await cb_f20_continue(FakeCallback(start, "f20:continue"), session, user, settings, fsm)
    await activate_feedback_fsm(user, fsm)
    q2 = await _reach_q5(fsm)
    await cb_fb_phone_ask(FakeCallback(q2, "fb:phone:ask"), fsm)
    assert fsm.state == FeedbackStates.waiting_phone
    assert q2.sent[-1]["text"] == FB_PHONE_PROMPT

    bad = FakeMessage("это не номер, а наблюдение")
    await msg_fb_phone_text(bad, session, user, settings, fsm)
    assert fsm.state == FeedbackStates.waiting_phone
    assert bad.sent[-1]["text"] == FB_PHONE_INVALID
    assert user.state != "F40_offer"

    phone_msg = FakeMessage("+7 (900) 111-22-33")
    await msg_fb_phone_text(phone_msg, session, user, settings, fsm)
    assert fsm.state is None
    assert user.state == "F40_offer"
    row = (await session.execute(select(Feedback).where(Feedback.user_id == user.id))).scalar_one()
    assert row.phone == "+79001112233"
    logs = await DailyService.list_notes(session, user)
    assert "+79001112233" not in logs
    assert "это не номер" not in logs


@pytest.mark.asyncio
async def test_feedback_skip_phone_opens_f40_after_continue(session, user, settings):
    user.scenario_type = "earning"
    user.state_meta = {**user.state_meta, "meeting_completed": True}
    fsm = FakeFSM()
    await ScreenRenderer.render(FakeMessage(), session, user, settings, "F20_bridge")
    await cb_f20_continue(FakeCallback(FakeMessage(), "f20:continue"), session, user, settings, fsm)
    await activate_feedback_fsm(user, fsm)
    q2 = await _reach_q5(fsm)
    await cb_fb_phone_skip(FakeCallback(q2, "fb:phone:skip"), session, user, settings, fsm)
    assert user.state != "F40_offer"
    row = (await session.execute(select(Feedback).where(Feedback.user_id == user.id))).scalar_one()
    assert row.phone is None
    await cb_fb_go_f40(FakeCallback(q2, "fb:go_f40"), session, user, settings, fsm)
    assert user.state == "F40_offer"


@pytest.mark.asyncio
async def test_waiting_phone_does_not_fall_into_p01_observation(session, user, settings):
    user.scenario_type = "earning"
    user.state = "F25_feedback"
    user.state_meta = {**user.state_meta, "meeting_completed": True}
    fsm = FakeFSM()
    fsm.state = FeedbackStates.waiting_phone
    fsm.data = {
        "useful": "a",
        "improve": "b",
        "continue_intent": "yes",
        "rating": 5,
    }
    await msg_p01_note(FakeMessage("89005553535"), session, user, fsm)
    notes = await DailyService.list_notes(session, user)
    assert "89005553535" not in notes
    assert fsm.state == FeedbackStates.waiting_phone
    await msg_fb_phone_text(FakeMessage("89005553535"), session, user, settings, fsm)
    row = (await session.execute(select(Feedback).where(Feedback.user_id == user.id))).scalar_one()
    assert row.phone == "+79005553535"
    assert user.state == "F40_offer"


@pytest.mark.asyncio
async def test_contact_saves_phone_to_state_meta(session, user, settings):
    msg = FakeMessage(contact=FakeContact("+70001234567"))
    await msg_contact(msg, session, user, settings, FakeFSM())
    assert user.state_meta.get("phone") == "+70001234567"
    assert "сохранён" in msg.sent[-1]["text"].lower()


@pytest.mark.asyncio
async def test_engagement_event_hooks(session, user):
    await MapService.unlock_fragment(session, user, 1)
    result = await session.execute(
        select(Event).where(
            Event.user_id == user.id,
            Event.event_name == EngagementEvent.FRAGMENT_OPENED,
        )
    )
    assert result.scalar_one().payload["fragment_id"] == 1
