import json

import pytest
from sqlalchemy import select

from app.db.models import TestAnswer as AnswerRow
from app.handlers.s2 import (
    F13InsightTextFilter,
    cb_s2_ex_answer,
    cb_s2_ex_done,
    cb_s2_noticed,
    msg_f13_insight,
    msg_other_text,
)
from app.keyboards.free import kb_choice, kb_s2_exercise_question, kb_scale
from app.services.daily import DailyService
from app.services.map import MAP_TITLES, MapService
from app.services.opory import DEFAULT_FRAGMENTS, OporyService
from app.services.s2 import S2Service
from app.services.scoring import ScoringService
from app.services.screens import ScreenRenderer
from app.services.user import UserService
from app.states.other import OtherStates
from app.states.daily import DailyStates
from app.texts.s2 import EXERCISE_DONE_BUTTON, EXERCISE_QUESTIONS, build_exercise_insight
from app.texts.s25 import F20_BRIDGE, OTHER_PROMPT, build_s2_conclusion
from app.texts.test import TEST_ORDER


class _Msg:
    def __init__(self, text: str = "") -> None:
        self.text = text
        self.sent: list[dict] = []

    async def answer(self, text, reply_markup=None, parse_mode=None, **kwargs):
        self.sent.append({"text": text, "markup": reply_markup, "parse_mode": parse_mode})

    async def edit_reply_markup(self, reply_markup=None, **kwargs):
        if self.sent:
            self.sent[-1]["markup"] = reply_markup


class _Cb:
    def __init__(self, message: _Msg, data: str) -> None:
        self.message = message
        self.data = data

    async def answer(self, *args, **kwargs) -> None:
        text = args[0] if args else kwargs.get("text")
        if text:
            self.message.sent.append({"text": "", "alert": text})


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


def _labels(markup) -> list[str]:
    if markup is None:
        return []
    return [btn.text for row in markup.inline_keyboard for btn in row]


def _callbacks(markup) -> list[str]:
    if markup is None:
        return []
    return [btn.callback_data for row in markup.inline_keyboard for btn in row]


def _checked(markup) -> list[str]:
    return [label[2:] for label in _labels(markup) if label.startswith("✓ ")]


@pytest.mark.asyncio
async def test_e01_single_toggle_and_done(session, user, settings):
    msg = _Msg()
    await ScreenRenderer.render(msg, session, user, settings, "F11_q1")
    assert EXERCISE_DONE_BUTTON in _labels(msg.sent[-1]["markup"])
    assert "s2:ex:done:1" in _callbacks(msg.sent[-1]["markup"])

    await cb_s2_ex_answer(_Cb(msg, "s2:ex:1:A"), session, user, settings, _FSM())
    assert S2Service.get_pending_selection(user, 1)["keys"] == ["A"]
    assert "✓ Он был очень внимательным" in _labels(msg.sent[-1]["markup"])
    assert user.state == "F11_q1"
    result = await session.execute(
        select(AnswerRow).where(AnswerRow.user_id == user.id, AnswerRow.question_id == "E01")
    )
    assert result.scalar_one_or_none() is None

    await cb_s2_ex_done(_Cb(msg, "s2:ex:done:1"), session, user, settings)
    row = (
        await session.execute(
            select(AnswerRow).where(AnswerRow.user_id == user.id, AnswerRow.question_id == "E01")
        )
    ).scalar_one()
    assert row.value == "A"
    payload = json.loads(row.text_value)
    assert payload["keys"] == ["A"]
    assert payload["other"] is None
    assert user.state == "F11_q2"
    insight = build_exercise_insight(1, ["A"], None)
    assert any(insight[:40] in (item["text"] or "") for item in msg.sent)


@pytest.mark.asyncio
async def test_e01_multi_select_toggle_off_and_save(session, user, settings):
    msg = _Msg()
    await ScreenRenderer.render(msg, session, user, settings, "F11_q1")
    fsm = _FSM()
    await cb_s2_ex_answer(_Cb(msg, "s2:ex:1:B"), session, user, settings, fsm)
    await cb_s2_ex_answer(_Cb(msg, "s2:ex:1:D"), session, user, settings, fsm)
    assert S2Service.get_pending_selection(user, 1)["keys"] == ["B", "D"]
    assert set(_checked(msg.sent[-1]["markup"])) >= {
        "Он был немного недоступен",
        "Мне хотелось его завоевать",
    }

    await cb_s2_ex_answer(_Cb(msg, "s2:ex:1:B"), session, user, settings, fsm)
    assert S2Service.get_pending_selection(user, 1)["keys"] == ["D"]
    assert "✓ Он был немного недоступен" not in _labels(msg.sent[-1]["markup"])
    assert "✓ Мне хотелось его завоевать" in _labels(msg.sent[-1]["markup"])

    await cb_s2_ex_answer(_Cb(msg, "s2:ex:1:C"), session, user, settings, fsm)
    await cb_s2_ex_done(_Cb(msg, "s2:ex:done:1"), session, user, settings)
    row = (
        await session.execute(
            select(AnswerRow).where(AnswerRow.user_id == user.id, AnswerRow.question_id == "E01")
        )
    ).scalar_one()
    payload = json.loads(row.text_value)
    assert payload["keys"] == ["D", "C"]
    assert row.value == "D"
    insight = build_exercise_insight(1, ["D", "C"], None)
    assert any(insight[:40] in (item["text"] or "") for item in msg.sent)
    assert user.state == "F11_q2"


@pytest.mark.asyncio
async def test_done_without_selection_does_not_advance(session, user, settings):
    msg = _Msg()
    await ScreenRenderer.render(msg, session, user, settings, "F11_q1")
    await cb_s2_ex_done(_Cb(msg, "s2:ex:done:1"), session, user, settings)
    assert user.state == "F11_q1"
    result = await session.execute(
        select(AnswerRow).where(AnswerRow.user_id == user.id, AnswerRow.question_id == "E01")
    )
    assert result.scalar_one_or_none() is None
    assert any("Выберите хотя бы один вариант" in (item.get("alert") or "") for item in msg.sent)


@pytest.mark.asyncio
async def test_other_keeps_text_with_other_options(session, user, settings):
    msg = _Msg()
    await ScreenRenderer.render(msg, session, user, settings, "F11_q1")
    fsm = _FSM()
    await cb_s2_ex_answer(_Cb(msg, "s2:ex:1:A"), session, user, settings, fsm)
    await cb_s2_ex_answer(_Cb(msg, "s2:ex:1:F"), session, user, settings, fsm)
    assert fsm.state == OtherStates.waiting_text
    assert any(OTHER_PROMPT in (item["text"] or "") for item in msg.sent)

    typed = _Msg("меня притянуло ощущение тайны")
    await msg_other_text(typed, session, user, settings, fsm)
    pending = S2Service.get_pending_selection(user, 1)
    assert pending["keys"] == ["A", "F"]
    assert pending["other"] == "меня притянуло ощущение тайны"
    assert user.state == "F11_q1"

    await cb_s2_ex_done(_Cb(typed, "s2:ex:done:1"), session, user, settings)
    row = (
        await session.execute(
            select(AnswerRow).where(AnswerRow.user_id == user.id, AnswerRow.question_id == "E01")
        )
    ).scalar_one()
    payload = json.loads(row.text_value)
    assert payload["keys"] == ["A", "F"]
    assert payload["other"] == "меня притянуло ощущение тайны"
    assert row.value == "A"
    assert user.state == "F11_q2"


@pytest.mark.asyncio
async def test_e01_e02_flow_to_meeting_and_opory_once(session, user, settings):
    msg = _Msg()
    await ScreenRenderer.render(msg, session, user, settings, "F11_q1")
    await cb_s2_ex_answer(_Cb(msg, "s2:ex:1:A"), session, user, settings, _FSM())
    await cb_s2_ex_answer(_Cb(msg, "s2:ex:1:A"), session, user, settings, _FSM())
    await cb_s2_ex_answer(_Cb(msg, "s2:ex:1:B"), session, user, settings, _FSM())
    await cb_s2_ex_done(_Cb(msg, "s2:ex:done:1"), session, user, settings)
    assert user.state == "F11_q2"

    await cb_s2_ex_answer(_Cb(msg, "s2:ex:2:C"), session, user, settings, _FSM())
    await cb_s2_ex_done(_Cb(msg, "s2:ex:done:2"), session, user, settings)
    assert user.state == "F13_meeting"

    gam = await OporyService.ensure_gamification(session, user)
    assert gam.opory_balance == 10
    assert await OporyService.has_reason(session, user, "exercise_complete")
    again = await S2Service.complete_exercise(session, user)
    gam = await OporyService.ensure_gamification(session, user)
    assert again is False
    assert gam.opory_balance == 10
    assert len(DEFAULT_FRAGMENTS) == 7
    assert len(MAP_TITLES) == 7
    assert MapService.map_progress(gam) == (5, 7)


@pytest.mark.asyncio
async def test_personal_conclusion_after_observation(session, user, settings):
    user.scenario_type = "earning"
    await UserService.save_answer(session, user, "T08", text_value="повторяется ожидание")
    await S2Service.save_exercise_selection(session, user, 1, ["B", "D"], None)
    await S2Service.save_exercise_selection(session, user, 2, ["A", "C"], None)
    user.state = "F13_done"
    user.state_meta = {**user.state_meta, "meeting_completed": True}
    phrase = "Я начинаю ждать его сообщения и перестаю заниматься своими делами."
    msg = _Msg(phrase)
    await msg_f13_insight(msg, session, user, settings, _FSM())
    joined = "\n".join(item["text"] or "" for item in msg.sent)
    expected = build_s2_conclusion(
        "earning",
        {"keys": ["B", "D"], "other": None},
        {"keys": ["A", "C"], "other": None},
        phrase,
        t08="повторяется ожидание",
    )
    assert expected in joined
    assert "повторяется ожидание" in joined or "ожидание" in joined
    assert "Вы выбрали" not in joined
    assert any(F20_BRIDGE[:20] in (item["text"] or "") for item in msg.sent)
    assert user.state == "F20_bridge"


@pytest.mark.asyncio
async def test_skip_observation_does_not_invent_conclusion(session, user, settings):
    from app.handlers.s2 import cb_daily_skip
    from app.texts.s25 import F13_REFLECTION

    user.scenario_type = "earning"
    user.state = "F13_done"
    msg = _Msg()
    await cb_daily_skip(_Cb(msg, "daily:skip"), session, user, settings, _FSM())
    joined = "\n".join(item["text"] or "" for item in msg.sent)
    assert F13_REFLECTION[:20] not in joined
    assert "В том, что вы сейчас заметили" not in joined
    assert any(F20_BRIDGE[:20] in (item["text"] or "") for item in msg.sent)
    assert user.state == "F20_bridge"


@pytest.mark.asyncio
async def test_scoring_and_single_choice_questions_unchanged(session, user):
    for q in TEST_ORDER:
        if q == "T08":
            await UserService.save_answer(session, user, q, text_value="повтор")
        elif q == "T03":
            await UserService.save_answer(session, user, q, value="D")
        elif q == "T09":
            await UserService.save_answer(session, user, q, value="B")
        else:
            await UserService.save_answer(session, user, q, value="A")
    await S2Service.save_exercise_selection(session, user, 1, ["B", "D", "F"], "тайна")
    answers = await ScoringService.get_answers_map(session, user.id)
    assert answers["T09"] == "B"
    assert answers["T03"] == "D"
    assert ScoringService.calculate_scenario(answers) == "unavailable"
    t09_kb = kb_choice("T09", {"A": "x", "B": "y"}, show_home=False)
    assert "Готово" not in _labels(t09_kb)
    assert not any("s2:ex:done" in item for item in _callbacks(t09_kb))
    scale = kb_scale("T01", show_back=False, show_home=False)
    assert "Готово" not in _labels(scale)
    e03 = kb_s2_exercise_question(3, EXERCISE_QUESTIONS[3]["options"])
    assert EXERCISE_DONE_BUTTON not in _labels(e03)
    assert all(item.startswith("s2:ex:3:") for item in _callbacks(e03))
    assert all("done" not in item for item in _callbacks(e03))
    assert len(MAP_TITLES) == 7
    assert set(DEFAULT_FRAGMENTS) == {str(i) for i in range(1, 8)}


@pytest.mark.asyncio
async def test_noticed_observation_conclusion_f20(session, user, settings):
    user.scenario_type = "earning"
    msg = _Msg()
    fsm = _FSM()
    await ScreenRenderer.render(msg, session, user, settings, "F11_q1")
    await cb_s2_ex_answer(_Cb(msg, "s2:ex:1:B"), session, user, settings, fsm)
    await cb_s2_ex_done(_Cb(msg, "s2:ex:done:1"), session, user, settings, fsm)
    await cb_s2_ex_answer(_Cb(msg, "s2:ex:2:A"), session, user, settings, fsm)
    await cb_s2_ex_done(_Cb(msg, "s2:ex:done:2"), session, user, settings, fsm)
    assert user.state == "F13_meeting"
    assert "s2:noticed" in _callbacks(msg.sent[-1]["markup"])

    class _CbAnswerFails(_Cb):
        async def answer(self, *args, **kwargs):
            from aiogram.exceptions import TelegramNetworkError
            from aiogram.methods import AnswerCallbackQuery

            raise TelegramNetworkError(
                method=AnswerCallbackQuery(callback_query_id="0"),
                message="fail",
            )

    await cb_s2_noticed(_CbAnswerFails(msg, "s2:noticed"), session, user, settings, fsm)
    assert user.state == "F13_done"
    assert fsm.state == DailyStates.waiting_note
    assert (user.state_meta or {}).get("meeting_completed") is True
    assert "Что именно вы сейчас заметили" in "".join(item["text"] or "" for item in msg.sent)

    phrase = "Я начинаю ждать его сообщения и перестаю заниматься своими делами."
    typed = _Msg(phrase)
    assert await F13InsightTextFilter()(typed, user, fsm) is True
    await msg_f13_insight(typed, session, user, settings, fsm)
    notes = await DailyService.list_notes(session, user)
    assert phrase in notes
    joined = "\n".join(item["text"] or "" for item in typed.sent)
    expected = build_s2_conclusion(
        "earning",
        {"keys": ["B"], "other": None},
        {"keys": ["A"], "other": None},
        phrase,
        t08=None,
    )
    assert expected in joined
    assert any(F20_BRIDGE[:20] in (item["text"] or "") for item in typed.sent)
    assert user.state == "F20_bridge"
    assert fsm.state is None
    gam = await OporyService.ensure_gamification(session, user)
    assert gam.map_fragments["6"] is True
    assert gam.map_fragments["7"] is False


@pytest.mark.asyncio
async def test_observation_text_unsticks_f13_meeting(session, user, settings):
    user.scenario_type = "earning"
    user.state = "F13_meeting"
    user.state_meta = {**user.state_meta, "exercise_completed": True}
    fsm = _FSM()
    fsm.state = OtherStates.waiting_text
    fsm.data = {"question_n": 2, "option_key": "G"}
    phrase = "Заметила паузу и сразу написала ему."
    msg = _Msg(phrase)
    assert await F13InsightTextFilter()(msg, user, fsm) is True
    await msg_other_text(msg, session, user, settings, fsm)
    assert phrase in await DailyService.list_notes(session, user)
    assert user.state == "F20_bridge"
    assert (user.state_meta or {}).get("meeting_completed") is True
    assert any("В том, что вы сейчас заметили" in (item["text"] or "") for item in msg.sent)
