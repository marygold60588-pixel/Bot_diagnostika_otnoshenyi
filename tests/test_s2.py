from datetime import date

import pytest
from sqlalchemy import select

from app.db.models import Event, OporyTransaction
from app.services.daily import DailyService
from app.services.map import MapService
from app.services.opory import OporyService
from app.services.s2 import S2Service
from app.services.user import UserService
from app.texts.s2 import MEETING_DISCOVERY


@pytest.mark.asyncio
async def test_exercise_complete_awards_once_and_opens_role(session, user):
    user.scenario_type = "anxiety"
    await S2Service.save_exercise_answer(session, user, 1, "A")
    await S2Service.save_exercise_answer(session, user, 2, "C")
    await S2Service.save_exercise_answer(session, user, 3, "A")
    await S2Service.save_exercise_answer(session, user, 4, "A")

    first = await S2Service.complete_exercise(session, user)
    second = await S2Service.complete_exercise(session, user)
    assert first is True
    assert second is False

    gam = await OporyService.ensure_gamification(session, user)
    assert gam.opory_balance == 10
    for fragment_id in ("1", "2", "3", "4", "5"):
        assert gam.map_fragments[fragment_id] is True
    assert gam.map_fragments["6"] is False
    assert gam.map_fragments["7"] is False

    events = (await session.execute(select(Event.event_name).where(Event.user_id == user.id))).scalars().all()
    assert "exercise_completed" in events
    assert "opory_earned" in events
    assert "map_fragment_opened" in events


@pytest.mark.asyncio
async def test_meeting_complete_awards_once_and_opens_repeat(session, user):
    user.scenario_type = "anxiety"
    first = await S2Service.complete_meeting(session, user)
    second = await S2Service.complete_meeting(session, user)
    assert first == MEETING_DISCOVERY
    assert second is None

    gam = await OporyService.ensure_gamification(session, user)
    assert gam.opory_balance == 5
    assert gam.map_fragments["6"] is True
    assert gam.map_fragments["7"] is False
    assert gam.quest_status == 1
    assert gam.discoveries_count == 1
    assert user.free_completed_at is not None

    events = (await session.execute(select(Event.event_name).where(Event.user_id == user.id))).scalars().all()
    assert "meeting_completed" in events


@pytest.mark.asyncio
async def test_daily_skip_does_not_reset_progress(session, user):
    user.scenario_type = "anxiety"
    await S2Service.complete_meeting(session, user)
    gam_before = await OporyService.ensure_gamification(session, user)
    status_before = gam_before.quest_status
    balance_before = gam_before.opory_balance

    text = await DailyService.skip_today(session, user)
    assert "не обнуляет" in text

    gam = await OporyService.ensure_gamification(session, user)
    assert gam.quest_status == status_before
    assert gam.opory_balance == balance_before
    assert gam.map_fragments["6"] is True


@pytest.mark.asyncio
async def test_daily_note_awards_once_per_day(session, user):
    await DailyService.save_note(session, user, "заметила, что отвечаю сразу")
    await DailyService.save_note(session, user, "ещё одна мысль")
    gam = await OporyService.ensure_gamification(session, user)
    assert gam.opory_balance == 5

    notes = await DailyService.list_notes(session, user)
    assert "ещё одна мысль" in notes

    events = (await session.execute(select(Event.event_name).where(Event.user_id == user.id))).scalars().all()
    assert "daily_observation_completed" in events


@pytest.mark.asyncio
async def test_return_to_bot_awards_one_opory(session, user):
    await OporyService.register_return(session, user)
    await OporyService.register_return(session, user)
    gam = await OporyService.ensure_gamification(session, user)
    assert gam.opory_balance == 1
    assert gam.return_days == 1

    tx = (
        await session.execute(
            select(OporyTransaction.reason).where(OporyTransaction.user_id == user.id)
        )
    ).scalars().all()
    assert f"return_day:{date.today().isoformat()}" in tx


@pytest.mark.asyncio
async def test_s2_resume_mid_exercise(session, user):
    user.funnel_status = "diagnosed"
    user.scenario_type = "anxiety"
    user.consent_at = user.created_at
    user.state = "F11_q2"
    assert UserService.resolve_resume_state(user) == "F11_q2"
    assert S2Service.resume_or_start(user) == "F11_q2"


@pytest.mark.asyncio
async def test_meeting_button_does_not_restart_completed_meeting(session, user, settings):
    from app.services.screens import ScreenRenderer

    class FakeMessage:
        def __init__(self) -> None:
            self.sent: list[dict] = []

        async def answer(self, text, reply_markup=None, parse_mode=None, **kwargs):
            self.sent.append({"text": text, "markup": reply_markup, "parse_mode": parse_mode})

    user.scenario_type = "earning"
    user.state = "H00_home"
    await S2Service.complete_meeting(session, user)
    gam = await OporyService.ensure_gamification(session, user)
    balance = gam.opory_balance
    assert S2Service.meeting_entry(user) == "F13_done"
    assert S2Service.resume_or_start(user) == "F20_bridge"

    msg = FakeMessage()
    await ScreenRenderer.render(msg, session, user, settings, S2Service.meeting_entry(user))
    assert "Сейчас ничего не нужно исправлять" not in msg.sent[-1]["text"]
    data = []
    if msg.sent[-1]["markup"]:
        data = [btn.callback_data for row in msg.sent[-1]["markup"].inline_keyboard for btn in row]
    assert "s2:noticed" not in data
    assert "daily:skip" in data
    assert "daily:write" not in data
    assert user.state == "F13_done"
    gam = await OporyService.ensure_gamification(session, user)
    assert gam.opory_balance == balance
    assert gam.quest_status == 1
    preview = MapService.render_map_preview(gam, user.scenario_type)
    assert "Сценарий диагностики" not in preview
    assert "earning" not in preview


@pytest.mark.asyncio
async def test_completed_meeting_start_and_button_stay_on_home(session, user, settings):
    from app.handlers.start import cmd_start
    from app.services.screens import ScreenRenderer

    class FakeMessage:
        def __init__(self) -> None:
            self.sent: list[dict] = []

        async def answer(self, text, reply_markup=None, parse_mode=None, **kwargs):
            self.sent.append({"text": text, "markup": reply_markup, "parse_mode": parse_mode})

    user.funnel_status = "diagnosed"
    user.scenario_type = "earning"
    user.state = "F13_meeting"
    await S2Service.complete_meeting(session, user)
    assert user.state_meta.get("meeting_completed") is True
    assert UserService.resolve_resume_state(user) == "F13_done"

    start_msg = FakeMessage()
    await cmd_start(start_msg, session, user, settings, user_created=False)
    assert user.state == "F13_done"
    assert any("заметили в себе" in item["text"] for item in start_msg.sent)
    assert "Сейчас ничего не нужно исправлять" not in start_msg.sent[-1]["text"]

    gam = await OporyService.ensure_gamification(session, user)
    balance = gam.opory_balance

    assert S2Service.meeting_entry(user) == "F13_done"
    button_msg = FakeMessage()
    await ScreenRenderer.render(button_msg, session, user, settings, "F13_meeting")
    assert "Сейчас ничего не нужно исправлять" not in button_msg.sent[-1]["text"]
    assert any("заметили в себе" in item["text"] for item in button_msg.sent)
    assert user.state == "F13_done"

    await ScreenRenderer.render(button_msg, session, user, settings, S2Service.meeting_entry(user))
    gam = await OporyService.ensure_gamification(session, user)
    assert gam.opory_balance == balance
    assert user.state == "F13_done"


@pytest.mark.asyncio
async def test_s2_analytics_flags(session, user):
    assert await S2Service.mark_flag(user, "exercise_started") is True
    assert await S2Service.mark_flag(user, "exercise_started") is False
    await MapService.unlock_fragment(session, user, 5)
    events = (await session.execute(select(Event.event_name).where(Event.user_id == user.id))).scalars().all()
    assert events.count("map_fragment_opened") == 1
    assert events.count("map_fragment_unlock") == 1
