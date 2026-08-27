import pytest
from sqlalchemy import select

from app.db.models import DailyLog, OporyTransaction
from app.handlers.engagement import (
    cb_p00_continue,
    cb_p01_continue,
    cb_p01_notice,
    cb_p01_observe,
    cb_p01_pick,
    msg_p01_note,
)
from app.services.payment import PaymentService
from app.services.screens import ScreenRenderer
from app.services.user import UserService
from app.states.daily import DailyStates
from app.texts.free import PAID_STUB
from app.texts.s25 import (
    P00_START_BUTTON,
    P01_CHOICE_REPLIES,
    P01_CONTINUE,
    P01_CONTINUE_BUTTON,
    P01_NOTICE_BUTTON,
    P01_OBSERVE_BUTTON,
    P01_START,
    P01_WRITE_PROMPT,
    build_p01_saved,
    render_paid_path,
)


class FakeMessage:
    def __init__(self, text: str = "") -> None:
        self.text = text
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


@pytest.mark.asyncio
async def test_p00_opens_p01_with_path_and_choice(session, user, settings):
    user.funnel_status = "paid"
    user.scenario_type = "earning"
    user.state = "P00_start"

    msg = FakeMessage()
    await ScreenRenderer.render(msg, session, user, settings, "P00_start")

    offer = msg.sent[-1]
    assert user.state == "P00_start"
    assert PAID_STUB not in offer["text"]
    assert "Увидеть ✓" in offer["text"]
    assert "Понять" in offer["text"]
    assert "Модуль 1 из 5" in offer["text"]
    buttons = [btn for row in offer["markup"].inline_keyboard for btn in row]
    assert [btn.text for btn in buttons] == [P00_START_BUTTON]

    await cb_p00_continue(FakeCallback(msg, "p00:continue"), session, user, settings)
    assert user.state == "P01_start"
    p01 = msg.sent[-1]
    assert p01["text"] == P01_START.format(paid_path=render_paid_path())
    assert "вина" in p01["text"].lower()
    p01_buttons = [btn for row in p01["markup"].inline_keyboard for btn in row]
    assert [btn.text for btn in p01_buttons] == [P01_NOTICE_BUTTON]
    assert p01_buttons[0].callback_data == "p01:notice"


@pytest.mark.asyncio
async def test_p01_choice_reply_observation_and_rewards(session, user, settings):
    user.funnel_status = "paid"
    user.state = "P01_start"
    fsm = FakeFSM()
    msg = FakeMessage()

    await cb_p01_notice(FakeCallback(msg, "p01:notice"))
    choice_buttons = [btn for row in msg.sent[-1]["markup"].inline_keyboard for btn in row]
    assert [btn.callback_data for btn in choice_buttons] == [
        "p01:pick:A",
        "p01:pick:B",
        "p01:pick:C",
        "p01:pick:D",
    ]

    await cb_p01_pick(FakeCallback(msg, "p01:pick:C"), session, user)
    reply_text = msg.sent[-1]["text"]
    assert P01_CHOICE_REPLIES["C"] in reply_text
    assert "Иногда именно это ощущение" in reply_text
    assert "Вы заметили первый механизм" in reply_text
    assert "сценарий тревоги" not in reply_text.lower()
    observe_buttons = [btn for row in msg.sent[-1]["markup"].inline_keyboard for btn in row]
    assert [btn.text for btn in observe_buttons] == [P01_OBSERVE_BUTTON]
    assert (user.state_meta or {}).get("p01_choice") == "C"
    assert user.state == "P01_start"

    await cb_p01_observe(FakeCallback(msg, "p01:observe"), fsm)
    assert fsm.state == DailyStates.waiting_p01_note
    assert msg.sent[-1]["text"] == P01_WRITE_PROMPT

    note_msg = FakeMessage("рядом было знакомое напряжение и надежда")
    await msg_p01_note(note_msg, session, user, fsm)
    assert fsm.state is None
    assert user.state == "P01_start"
    saved = note_msg.sent[-1]["text"]
    assert saved == build_p01_saved("рядом было знакомое напряжение и надежда")
    assert "знакомое напряжение и надежда" in saved
    assert "Первый фрагмент сценария замечен ✨" in saved
    assert "Первое наблюдение сохранено" in saved
    assert "Открыта новая опора" in saved
    assert "тревог" not in saved.lower()
    buttons = [btn for row in note_msg.sent[-1]["markup"].inline_keyboard for btn in row]
    assert [btn.text for btn in buttons] == [P01_CONTINUE_BUTTON]

    result = await session.execute(
        select(DailyLog).where(DailyLog.user_id == user.id, DailyLog.kind == "p01")
    )
    row = result.scalar_one()
    assert row.text == "рядом было знакомое напряжение и надежда"

    opory = await session.execute(
        select(OporyTransaction).where(
            OporyTransaction.user_id == user.id,
            OporyTransaction.reason == "p01_observation",
        )
    )
    assert opory.scalar_one().amount == 5
    assert "ACH_P01" in (user.state_meta or {}).get("achievements", [])

    await cb_p01_continue(FakeCallback(note_msg, "p01:continue"), session, user)
    assert user.state == "P01_start"
    finale = note_msg.sent[-1]["text"]
    assert finale == P01_CONTINUE.format(
        paid_path=render_paid_path(understood=True, stacked=True)
    )
    assert "Модуль 1 можно оставить здесь" not in finale
    assert "Модуль 1 из 5" in finale
    assert "Увидеть ✓" in finale
    assert "Понять ✓" in finale
    assert "Исследовать ○" in finale
    assert "Изменить ○" in finale
    assert "P02" not in finale


@pytest.mark.asyncio
async def test_grant_access_resumes_to_p00(session, user, settings):
    payment = await PaymentService.create_checkout(session, user, settings)
    await PaymentService.grant_access_idempotent(session, user, payment)
    assert user.funnel_status == "paid"
    assert UserService.resolve_resume_state(user) == "P00_start"

    msg = FakeMessage()
    await ScreenRenderer.render(msg, session, user, settings, "P00_start")
    assert PAID_STUB not in msg.sent[-1]["text"]
    assert "Начать модуль 1" in [
        btn.text for row in msg.sent[-1]["markup"].inline_keyboard for btn in row
    ]
