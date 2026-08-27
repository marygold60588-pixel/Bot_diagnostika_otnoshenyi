from datetime import datetime, timezone

import pytest
from aiogram.types import Chat, Message, Update
from aiogram.types import User as TgUser

from app.handlers.s2 import cb_daily_skip, cb_s2_ex_answer, cb_s2_ex_done, cb_s2_noticed
from app.handlers.start import cmd_start
from app.keyboards.free import kb_daily_obs, kb_home
from app.middlewares.user import UserMiddleware
from app.services.daily import DailyService
from app.services.map import MAP_TITLES, MapService
from app.services.opory import OporyService
from app.services.s2 import S2Service
from app.services.scoring import ScoringService
from app.services.screens import ScreenRenderer
from app.services.user import UserService
from app.texts.s2 import (
    MEETING_TEXT,
)
from app.texts.s25 import F13_DONE, F20_BRIDGE
from app.texts.test import TEST_ORDER


class FakeMessage:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def answer(self, text, reply_markup=None, parse_mode=None, **kwargs):
        self.sent.append(
            {"text": text, "markup": reply_markup, "parse_mode": parse_mode}
        )

    async def edit_reply_markup(self, reply_markup=None, **kwargs):
        if self.sent:
            self.sent[-1]["markup"] = reply_markup
        else:
            self.sent.append({"text": None, "markup": reply_markup})

    async def answer_video(self, media, caption=None, **kwargs):
        self.sent.append(
            {"text": caption or "", "media": media, "kind": "video", "markup": None}
        )


class FakeCallback:
    def __init__(self, message: FakeMessage, data: str) -> None:
        self.message = message
        self.data = data

    async def answer(self, *args, **kwargs) -> None:
        return None


def _button_texts(markup) -> list[str]:
    if markup is None:
        return []
    return [btn.text for row in markup.inline_keyboard for btn in row]


def _callback_data(markup) -> list[str]:
    if markup is None:
        return []
    return [btn.callback_data for row in markup.inline_keyboard for btn in row]


def _markdown_unmatched_brackets(text: str) -> bool:
    return "[" in text and "](" not in text.replace("] (", "](")


async def _resume(message, session, user, settings) -> str:
    screen = UserService.resolve_resume_state(user)
    await cmd_start(message, session, user, settings, user_created=False)
    return screen


@pytest.mark.asyncio
async def test_e2e_s1_s2_flow(session, user, settings):
    msg = FakeMessage()
    user.consent_at = datetime.now(timezone.utc)
    user.first_name = "Мария"

    await ScreenRenderer.render(msg, session, user, settings, "F00_welcome")
    assert user.state == "F00_welcome"
    assert any(
        item.get("text") and "сценарий" in item["text"].lower() for item in msg.sent
    )
    assert any(item.get("kind") == "video" for item in msg.sent)
    f00_data = _callback_data(msg.sent[0]["markup"])
    assert "free:consent" in f00_data
    assert "free:f01" not in f00_data

    for qid in TEST_ORDER:
        if qid == "T08":
            await UserService.save_answer(session, user, "T08", text_value="повторяется ожидание")
            await OporyService.award_once_per_question(session, user, "T08")
            await MapService.unlock_fragment(session, user, 2)
        elif qid == "T09":
            await UserService.save_answer(session, user, qid, value="C")
            await OporyService.award_once_per_question(session, user, qid)
            await MapService.unlock_fragment(session, user, 3)
        else:
            await UserService.save_answer(session, user, qid, value="C")
            await OporyService.award_once_per_question(session, user, qid)
        await ScreenRenderer.render(msg, session, user, settings, qid)

    answers = await ScoringService.get_answers_map(session, user.id)
    assert set(answers) >= set(TEST_ORDER)
    assert answers["T08"] == "повторяется ожидание"
    assert "T02" not in TEST_ORDER
    assert "T10" not in TEST_ORDER

    scenario = await ScoringService.finalize_test(session, user)
    assert scenario in {"anxiety", "earning", "unavailable", "rescuer", "control"}
    await ScreenRenderer.render(msg, session, user, settings, f"R00_result_{scenario}")
    assert user.state == "F11_q1"
    assert any("Открытие" in (item.get("text") or "") for item in msg.sent)
    assert UserService.resolve_resume_state(user) == "F11_q1"

    resume_msg = FakeMessage()
    assert await _resume(resume_msg, session, user, settings) == "F11_q1"
    assert resume_msg.sent[-1]["text"]

    await ScreenRenderer.render(msg, session, user, settings, "F11_q1")
    assert user.state == "F11_q1"

    for n, value in enumerate(("A", "C"), start=1):
        cb = FakeCallback(msg, f"s2:ex:{n}:{value}")
        await cb_s2_ex_answer(cb, session, user, settings)
        await cb_s2_ex_done(FakeCallback(msg, f"s2:ex:done:{n}"), session, user, settings)

    assert user.state == "F13_meeting"
    assert any("🐚" in item["text"] or "🦪" in item["text"] for item in msg.sent)

    gam = await OporyService.ensure_gamification(session, user)
    after_exercise = gam.opory_balance
    assert await OporyService.has_reason(session, user, "exercise_complete")
    assert gam.map_fragments["5"] is True
    assert "роль" in MAP_TITLES[5].lower()

    awarded_again = await S2Service.complete_exercise(session, user)
    gam = await OporyService.ensure_gamification(session, user)
    assert awarded_again is False
    assert gam.opory_balance == after_exercise

    await ScreenRenderer.render(msg, session, user, settings, "F11_finale")
    gam = await OporyService.ensure_gamification(session, user)
    assert gam.opory_balance == after_exercise
    assert user.state == "F13_meeting"
    assert UserService.resolve_resume_state(user) == "F13_meeting"

    resume_meeting = FakeMessage()
    assert await _resume(resume_meeting, session, user, settings) == "F13_meeting"
    assert MEETING_TEXT[:40] in resume_meeting.sent[-1]["text"]

    await ScreenRenderer.render(msg, session, user, settings, "F13_meeting")
    assert user.state == "F13_meeting"
    assert MEETING_TEXT[:40] in msg.sent[-1]["text"]
    assert "s2:noticed" in _callback_data(msg.sent[-1]["markup"])
    assert UserService.resolve_resume_state(user) == "F13_meeting"

    before_meeting = gam.opory_balance
    await cb_s2_noticed(FakeCallback(msg, "s2:noticed"), session, user, settings)
    gam = await OporyService.ensure_gamification(session, user)
    assert gam.opory_balance == before_meeting + 5
    assert any(item["text"] == "✨" for item in msg.sent)
    assert gam.map_fragments["6"] is True
    assert gam.map_fragments["7"] is False
    assert gam.quest_status == 1
    assert any(F13_DONE[:20] in item["text"] for item in msg.sent)
    assert user.state == "F13_done"
    assert "Что именно вы сейчас заметили" in F13_DONE
    insight_data = [
        data
        for item in msg.sent
        for data in _callback_data(item["markup"])
    ]
    assert "daily:skip" in insight_data
    assert "daily:write" not in insight_data
    assert "home:show" not in insight_data
    assert UserService.resolve_resume_state(user) == "F13_done"

    after_meeting = gam.opory_balance
    await cb_s2_noticed(FakeCallback(msg, "s2:noticed"), session, user, settings)
    gam = await OporyService.ensure_gamification(session, user)
    assert gam.opory_balance == after_meeting
    assert user.state == "F13_done"
    assert S2Service.meeting_entry(user) == "F13_done"
    replay = FakeMessage()
    await ScreenRenderer.render(
        replay, session, user, settings, S2Service.meeting_entry(user)
    )
    assert MEETING_TEXT[:40] not in replay.sent[-1]["text"]
    assert "s2:noticed" not in _callback_data(replay.sent[-1]["markup"])
    assert "daily:skip" in _callback_data(replay.sent[-1]["markup"])
    assert "daily:write" not in _callback_data(replay.sent[-1]["markup"])
    assert user.state == "F13_done"

    skip_msg = FakeMessage()

    class _SkipFSM:
        async def clear(self):
            return None

        async def get_state(self):
            return None

    user.state = "F13_done"
    await cb_daily_skip(FakeCallback(skip_msg, "daily:skip"), session, user, settings, _SkipFSM())
    assert user.state == "F20_bridge"
    assert any(F20_BRIDGE[:20] in item["text"] for item in skip_msg.sent)
    edge_data = [
        data
        for item in skip_msg.sent
        for data in _callback_data(item["markup"])
    ]
    assert "home:show" in edge_data
    assert "f20:continue" in edge_data
    assert UserService.resolve_resume_state(user) == "F20_bridge"
    gam = await OporyService.ensure_gamification(session, user)
    assert gam.opory_balance == after_meeting
    assert gam.quest_status == 1

    await ScreenRenderer.render(msg, session, user, settings, "H00_home")
    gam = await OporyService.ensure_gamification(session, user)
    home = msg.sent[-1]
    assert f"Опоры: {gam.opory_balance}" in home["text"]
    assert "Карта сценария: 6/7" in home["text"]
    assert "Встречи с собой: 1/7" in home["text"]
    assert "Открытия:" in home["text"]
    home_buttons = _button_texts(home["markup"])
    assert home_buttons == [
        "Моё наблюдение",
        "Моя встреча",
        "Моя карта",
        "Мои записи",
    ]
    assert _callback_data(home["markup"]) == [
        "daily:obs",
        "s2:meeting",
        "map:view",
        "s2:notes",
    ]
    if home["parse_mode"] == "Markdown":
        assert not _markdown_unmatched_brackets(home["text"]), home["text"]
    else:
        assert home["parse_mode"] is None

    kb = kb_home(show_continue_test=False, show_quest=True)
    assert _callback_data(kb) == ["daily:obs", "s2:meeting", "map:view", "s2:notes"]
    assert _callback_data(kb_daily_obs()) == ["daily:write", "daily:skip", "home:show"]

    preview = MapService.render_map_preview(gam, user.scenario_type)
    assert "⑤" in preview and MAP_TITLES[5] in preview
    assert "⑥" in preview
    assert "🦪" in preview
    assert "Сценарий диагностики" not in preview
    assert "earning" not in preview
    open_line = f"⑤ {MAP_TITLES[5]}"
    closed_seven = f"⑦ 🦪 {MAP_TITLES[7]}"
    assert open_line in preview
    assert closed_seven in preview

    resume_home = FakeMessage()
    assert await _resume(resume_home, session, user, settings) == "H00_home"
    assert "Карта сценария: 6/7" in resume_home.sent[-1]["text"]

    obs = await DailyService.show_observation(session, user)
    assert "Ваше наблюдение на сегодня" in obs
    saved = await DailyService.save_note(session, user, "заметила, что отвечаю сразу")
    assert "сохранена" in saved.lower() or saved
    notes = await DailyService.list_notes(session, user)
    assert "заметила, что отвечаю сразу" in notes

    quest_before = gam.quest_status
    map_before = dict(gam.map_fragments)
    opory_before = gam.opory_balance
    skip_text = await DailyService.skip_today(session, user)
    assert "не обнуляет" in skip_text
    notes_after_skip = await DailyService.list_notes(session, user)
    assert "заметила, что отвечаю сразу" in notes_after_skip
    gam = await OporyService.ensure_gamification(session, user)
    assert gam.quest_status == quest_before
    assert gam.map_fragments == map_before
    assert gam.opory_balance == opory_before
    assert UserService.resolve_resume_state(user) == "H00_home"


@pytest.mark.asyncio
async def test_e2e_middleware_injects_user_from_update(session, settings):
    captured: dict = {}

    async def handler(event, data):
        captured.update(data)
        return "ok"

    tg_user = TgUser(id=777001, is_bot=False, first_name="E2E", username="e2e")
    chat = Chat(id=777001, type="private")
    message = Message(
        message_id=1,
        date=datetime.now(),
        chat=chat,
        from_user=tg_user,
        text="/start",
    )
    update = Update(update_id=11, message=message)
    mw = UserMiddleware()
    mw.settings = settings
    result = await mw(handler, update, {"session": session, "settings": settings})
    assert result == "ok"
    assert captured["user"].telegram_id == 777001
    assert captured["user_created"] is True
    assert captured["settings"] is settings
    assert captured["user"].state == "F00_welcome"
