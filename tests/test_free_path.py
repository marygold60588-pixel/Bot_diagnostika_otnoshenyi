import pytest
from sqlalchemy import func, select

from app.db.models import DailyLog
from app.handlers.s2 import (
    F13InsightTextFilter,
    cb_daily_skip,
    cb_s2_noticed,
    msg_f13_insight,
    msg_other_text,
)
from app.handlers.test import T08TextFilter, cb_test_answer, msg_t08_text
from app.services.daily import DailyService
from app.services.scoring import ScoringService
from app.states.other import OtherStates
from app.services.s2 import S2Service
from app.services.screens import ScreenRenderer
from app.states.daily import DailyStates
from app.states.test import TestStates
from app.texts.s2 import GUIDE_TEXT, LESSON_TEXT
from app.texts.s25 import F13_DONE, F13_REFLECTION, F20_BRIDGE
from app.texts.test import TEST_ORDER


def test_test_order_skips_non_discriminating_questions():
    assert TEST_ORDER == ["T01", "T03", "T04", "T05", "T06", "T08", "T09"]
    assert ScreenRenderer.next_question("T01") == "T03"
    assert ScreenRenderer.next_question("T06") == "T08"
    assert ScreenRenderer.next_question("T09") is None
    assert ScreenRenderer.next_question("T02") == "T03"
    assert ScreenRenderer.next_question("T07") == "T08"
    assert ScreenRenderer.next_question("T10") is None
    assert ScreenRenderer.prev_question("T03") == "T01"
    assert ScreenRenderer.prev_question("T08") == "T06"


def test_exercise_path_stops_after_two_questions():
    assert S2Service.EXERCISE_PATH_LAST == 2


@pytest.mark.asyncio
async def test_f00_starts_with_consent(session, user, settings):
    class FakeMessage:
        def __init__(self) -> None:
            self.sent: list[dict] = []

        async def answer(self, text, reply_markup=None, parse_mode=None, **kwargs):
            self.sent.append({"text": text, "markup": reply_markup})

        async def answer_video(self, media, caption=None, **kwargs):
            self.sent.append({"kind": "video", "media": media})

    msg = FakeMessage()
    await ScreenRenderer.render(msg, session, user, settings, "F00_welcome")
    markup = msg.sent[0]["markup"]
    data = [btn.callback_data for row in markup.inline_keyboard for btn in row]
    assert data[0] == "free:consent"
    assert data[1] == "free:privacy"
    privacy_btn = markup.inline_keyboard[1][0]
    assert privacy_btn.text == "Политика конфиденциальности"
    assert privacy_btn.url is None
    assert "free:f01" not in data
    assert "free:f00b" not in data
    assert user.state == "F00_welcome"


@pytest.mark.asyncio
async def test_f00_privacy_opens_policy_and_consent_still_starts_t01(session, user, settings):
    from app.handlers.engagement import cb_consent, cb_f00, cb_privacy
    from app.texts.privacy import PRIVACY_PARTS, PRIVACY_TEXT

    msg = _Msg()
    await ScreenRenderer.render(msg, session, user, settings, "F00_welcome")
    assert user.state == "F00_welcome"

    await cb_privacy(_Cb(msg, "free:privacy"))
    joined = "\n\n".join(item["text"] or "" for item in msg.sent[-len(PRIVACY_PARTS) :])
    assert joined == PRIVACY_TEXT
    assert all(len(part) < 4096 for part in PRIVACY_PARTS)
    assert "Политика конфиденциальности" in joined
    assert "Telegram ID" in joined
    assert "искусственного интеллекта" in joined
    assert "не является медицинской или психиатрической диагностикой" in joined
    assert "Продамус" in joined
    assert "ИП Ахмедова Ксения Константиновна" in joined
    assert "KseniyaAhmedova@gmail.com" in joined
    assert _callbacks(msg.sent[-1]["markup"]) == ["free:f00"]
    assert user.state == "F00_welcome"

    await cb_f00(_Cb(msg, "free:f00"), session, user, settings)
    assert user.state == "F00_welcome"
    f00_markups = [item["markup"] for item in msg.sent if item.get("markup") and "free:consent" in _callbacks(item.get("markup"))]
    assert f00_markups

    await cb_consent(_Cb(msg, "free:consent"), session, user, settings)
    assert user.consent_at is not None
    assert user.state == "T01"
    assert any("Шаг 1 из 7" in (item["text"] or "") for item in msg.sent)


class _Msg:
    def __init__(self, text: str = "") -> None:
        self.text = text
        self.sent: list[dict] = []

    async def answer(self, text, reply_markup=None, parse_mode=None, **kwargs):
        self.sent.append({"text": text, "markup": reply_markup})

    async def answer_video(self, media, caption=None, **kwargs):
        self.sent.append({"kind": "video", "text": caption or "", "media": media, "markup": None})


class _Cb:
    def __init__(self, message: _Msg, data: str) -> None:
        self.message = message
        self.data = data

    async def answer(self) -> None:
        return None


class _FSM:
    def __init__(self) -> None:
        self.state = None
        self.data: dict = {}

    async def set_state(self, state) -> None:
        self.state = state

    async def get_state(self):
        return self.state

    async def get_data(self) -> dict:
        return dict(self.data)

    async def update_data(self, **kwargs) -> None:
        self.data.update(kwargs)

    async def clear(self) -> None:
        self.state = None
        self.data = {}


def _callbacks(markup) -> list[str]:
    if markup is None:
        return []
    return [btn.callback_data for row in markup.inline_keyboard for btn in row]


def _labels(markup) -> list[str]:
    if markup is None:
        return []
    return [btn.text for row in markup.inline_keyboard for btn in row]


async def _daily_log_count(session, user) -> int:
    result = await session.execute(
        select(func.count()).select_from(DailyLog).where(DailyLog.user_id == user.id)
    )
    return int(result.scalar_one())


def _joined_texts(sent: list[dict]) -> str:
    return "".join(item.get("text") or "" for item in sent)


def _all_callbacks(sent: list[dict]) -> list[str]:
    data: list[str] = []
    for item in sent:
        data.extend(_callbacks(item.get("markup")))
    return data


def assert_old_free_branch_absent(sent: list[dict]) -> None:
    joined = _joined_texts(sent)
    assert "первый фрагмент своего сценария" not in joined
    assert "первый повторяющийся момент" not in joined
    assert GUIDE_TEXT[:40] not in joined
    assert LESSON_TEXT[:40] not in joined
    callbacks = _all_callbacks(sent)
    assert "s2:guide" not in callbacks
    assert "s2:ex_intro" not in callbacks
    assert not any(item.startswith("s2:ex:3:") for item in callbacks)
    assert not any(item.startswith("s2:ex:4:") for item in callbacks)


@pytest.mark.asyncio
async def test_noticed_asks_insight_not_long_bridge(session, user, settings):
    user.scenario_type = "earning"
    msg = _Msg()
    fsm = _FSM()
    await cb_s2_noticed(_Cb(msg, "s2:noticed"), session, user, settings, state=fsm)
    texts = [item["text"] or "" for item in msg.sent]
    assert any(item["text"] == "✨" for item in msg.sent)
    assert any(F13_DONE[:20] in text for text in texts)
    assert "Что именно вы сейчас заметили в себе?" in "".join(texts)
    assert "первый фрагмент своего сценария" not in "".join(texts)
    assert "первый повторяющийся момент" not in "".join(texts)
    assert user.state == "F13_done"
    assert fsm.state == DailyStates.waiting_note
    last_kb = msg.sent[-1]["markup"]
    assert _labels(last_kb) == ["Пока не знаю", "Пропустить"]
    assert _callbacks(last_kb) == ["daily:skip", "daily:skip"]


@pytest.mark.asyncio
async def test_insight_text_saves_observation_then_f20(session, user, settings):
    user.scenario_type = "earning"
    user.state = "F13_done"
    user.state_meta = {**user.state_meta, "meeting_completed": True}
    fsm = _FSM()
    fsm.state = DailyStates.waiting_note
    phrase = "Я начинаю ждать его сообщения и перестаю заниматься своими делами."
    msg = _Msg(phrase)
    await msg_f13_insight(msg, session, user, settings, fsm)
    notes = await DailyService.list_notes(session, user)
    assert phrase in notes
    joined = "".join(item["text"] or "" for item in msg.sent)
    assert "В том, что вы сейчас заметили" in joined
    assert any(F20_BRIDGE[:20] in (item["text"] or "") for item in msg.sent)
    joined = "".join(item["text"] or "" for item in msg.sent)
    assert "первый фрагмент своего сценария" not in joined
    assert "первый повторяющийся момент" not in joined
    assert user.state == "F20_bridge"
    assert fsm.state is None


@pytest.mark.asyncio
async def test_insight_text_saved_even_if_fsm_was_lost(session, user, settings):
    user.scenario_type = "earning"
    user.state = "F13_done"
    user.state_meta = {**user.state_meta, "meeting_completed": True}
    fsm = _FSM()
    msg = _Msg("Я начинаю ждать его сообщения и перестаю заниматься своими делами.")
    assert await F13InsightTextFilter()(msg, user, fsm) is True
    await msg_f13_insight(msg, session, user, settings, fsm)
    notes = await DailyService.list_notes(session, user)
    assert "Я начинаю ждать его сообщения" in notes
    assert user.state == "F20_bridge"


@pytest.mark.asyncio
async def test_insight_text_does_not_go_to_other_or_p01(session, user, settings):
    user.scenario_type = "earning"
    user.state = "F13_done"
    user.state_meta = {**user.state_meta, "meeting_completed": True}
    fsm = _FSM()
    fsm.state = OtherStates.waiting_text
    fsm.data = {"question_n": 1, "option_key": "F"}
    phrase = "Я начинаю ждать его сообщения и перестаю заниматься своими делами."
    msg = _Msg(phrase)
    assert await F13InsightTextFilter()(msg, user, fsm) is True
    await msg_other_text(msg, session, user, settings, fsm)
    notes = await DailyService.list_notes(session, user)
    assert phrase in notes
    assert user.state == "F20_bridge"
    assert any("В том, что вы сейчас заметили" in (item["text"] or "") for item in msg.sent)

    user.state = "F13_done"
    fsm2 = _FSM()
    fsm2.state = DailyStates.waiting_p01_note
    p01_msg = _Msg(phrase)
    assert await F13InsightTextFilter()(p01_msg, user, fsm2) is True
    assert fsm2.state == DailyStates.waiting_p01_note
    assert user.state == "F13_done"


@pytest.mark.asyncio
@pytest.mark.parametrize("button", ["Пока не знаю", "Пропустить"])
async def test_noticed_skip_buttons_go_to_f20_without_daily_log(
    session, user, settings, button
):
    user.scenario_type = "earning"
    msg = _Msg()
    fsm = _FSM()
    await cb_s2_noticed(_Cb(msg, "s2:noticed"), session, user, settings, state=fsm)
    assert user.state == "F13_done"
    assert fsm.state == DailyStates.waiting_note
    assert button in _labels(msg.sent[-1]["markup"])
    assert _callbacks(msg.sent[-1]["markup"]) == ["daily:skip", "daily:skip"]
    assert_old_free_branch_absent(msg.sent)

    skip_msg = _Msg()
    await cb_daily_skip(_Cb(skip_msg, "daily:skip"), session, user, settings, fsm)
    assert user.state == "F20_bridge"
    assert await _daily_log_count(session, user) == 0
    notes = await DailyService.list_notes(session, user)
    assert "Пока записей нет" in notes or "пока записей нет" in notes.lower()
    assert any(F20_BRIDGE[:20] in (item["text"] or "") for item in skip_msg.sent)
    assert F13_REFLECTION[:20] not in _joined_texts(skip_msg.sent)
    assert fsm.state is None
    assert_old_free_branch_absent(skip_msg.sent)
    skip_callbacks = _all_callbacks(skip_msg.sent)
    assert "home:show" in skip_callbacks
    assert "f20:continue" in skip_callbacks
    assert "s2:noticed" not in skip_callbacks
    assert "daily:write" not in skip_callbacks


@pytest.mark.asyncio
async def test_t06_sets_t08_waiting_state(session, user, settings):
    user.state = "T06"
    fsm = _FSM()
    msg = _Msg()
    await cb_test_answer(_Cb(msg, "test:answer:T06:C"), session, user, settings, fsm)
    assert user.state == "T08"
    assert fsm.state == TestStates.waiting_t08
    assert any("Шаг 6 из 7" in (item["text"] or "") for item in msg.sent)


@pytest.mark.asyncio
async def test_t08_text_cold_saves_and_goes_to_t09(session, user, settings):
    user.state = "T08"
    fsm = _FSM()
    msg = _Msg("холод")
    assert await T08TextFilter()(msg, user, fsm) is True
    await msg_t08_text(msg, session, user, settings, fsm)
    answers = await ScoringService.get_answers_map(session, user.id)
    assert answers["T08"] == "холод"
    assert user.state == "T09"
    assert any("Шаг 7 из 7" in (item["text"] or "") for item in msg.sent)
    assert fsm.state is None


@pytest.mark.asyncio
async def test_t08_text_saved_even_if_fsm_was_lost(session, user, settings):
    user.state = "T08"
    leftover = _FSM()
    leftover.state = OtherStates.waiting_text
    leftover.data = {"question_n": 1, "option_key": "F"}
    msg = _Msg("холод")
    assert await T08TextFilter()(msg, user, leftover) is True
    assert await F13InsightTextFilter()(msg, user, leftover) is False
    await msg_other_text(msg, session, user, settings, leftover)
    answers = await ScoringService.get_answers_map(session, user.id)
    assert answers["T08"] == "холод"
    assert user.state == "T09"


@pytest.mark.asyncio
async def test_t08_handler_ignores_non_t08_text(session, user, settings):
    user.state = "T06"
    fsm = _FSM()
    msg = _Msg("холод")
    assert await T08TextFilter()(msg, user, fsm) is False
    await msg_t08_text(msg, session, user, settings, fsm)
    answers = await ScoringService.get_answers_map(session, user.id)
    assert "T08" not in answers
    assert user.state == "T06"

