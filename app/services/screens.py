from __future__ import annotations

import logging

from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models import User
from app.keyboards.free import (
    kb_choice,
    kb_f00,
    kb_f00b,
    kb_f01,
    kb_f02,
    kb_f13_insight,
    kb_f20,
    kb_f40,
    kb_home,
    kb_p00,
    kb_p01_notice,
    kb_s2_exercise_intro,
    kb_s2_exercise_question,
    kb_s2_guide,
    kb_s2_lesson,
    kb_s2_meeting,
    kb_scale,
    kb_t08,
)
from app.services.achievement import AchievementService
from app.services.analytics import AnalyticsService
from app.services.home import HomeService
from app.services.map import MapService
from app.services.opory import OporyService
from app.services.scoring import SCENARIO_LABELS, ScoringService
from app.services.feedback import FeedbackService
from app.services.media import MediaService
from app.services.otklik import OtklikService
from app.services.s2 import S2Service
from app.texts.free import (
    ALUMNI_STUB,
    F00B_SCENARIO,
    F00_WELCOME,
    F01_VALUE,
    F02_CONSENT,
    PAID_STUB,
    source_intro,
)
from app.texts.s25 import F13_DONE, F20_BRIDGE, F40_OFFER, FB_INTRO, FB_Q1, P00_START, P01_START, render_paid_path
from app.texts.test import (
    TEST_LEGACY_NEXT,
    TEST_LEGACY_PREV,
    TEST_ORDER,
    TEST_QUESTIONS,
    build_result_text,
)
from app.texts.s2 import (
    EXERCISE_INTRO,
    EXERCISE_QUESTIONS,
    GUIDE_TEXT,
    LESSON_TEXT,
    MEETING_TEXT,
)

logger = logging.getLogger(__name__)


class ScreenRenderer:
    @staticmethod
    async def render(
        message: Message,
        session: AsyncSession,
        user: User,
        settings: Settings,
        screen_id: str,
    ) -> None:
        show_home = user.consent_at is not None

        if screen_id == "F00_welcome":
            intro = source_intro(user.source)
            await MediaService.send_text(message, 
                f"{intro}{F00_WELCOME}",
                reply_markup=kb_f00(settings),
                parse_mode="Markdown",
            )
            intro_sent = await MediaService.send_contact(message, "intro")
            logger.info(
                "[MEDIA_DEBUG] F00_welcome send_contact(intro) result=%s",
                intro_sent,
            )
            user.state = "F00_welcome"
            return

        if screen_id == "F00b":
            await MediaService.send_text(message, F00B_SCENARIO, reply_markup=kb_f00b(), parse_mode="Markdown")
            return

        if screen_id == "F01_value":
            await MediaService.send_text(message, F01_VALUE, reply_markup=kb_f01(), parse_mode="Markdown")
            user.state = "F01_value"
            return

        if screen_id == "F02_consent":
            await MediaService.send_text(message, 
                F02_CONSENT,
                reply_markup=kb_f02(settings, show_home=show_home),
                parse_mode="Markdown",
            )
            user.state = "F02_consent"
            return

        if screen_id.startswith("T") and screen_id in TEST_QUESTIONS:
            await ScreenRenderer._render_test(message, user, screen_id, show_home=False)
            return

        if screen_id.startswith("R00_result"):
            await ScreenRenderer._render_result(message, session, user, settings, screen_id)
            return

        if screen_id == "R00_bridge":
            nxt = S2Service.resume_or_start(user)
            await ScreenRenderer.render(message, session, user, settings, nxt)
            return

        if S2Service.is_s2_state(screen_id):
            await ScreenRenderer._render_s2(message, session, user, settings, screen_id)
            return

        if screen_id == "F20_bridge":
            await MediaService.send_text(message, F20_BRIDGE, reply_markup=kb_f20(), parse_mode="Markdown")
            user.state = "F20_bridge"
            return

        if screen_id == "F25_feedback":
            if await FeedbackService.has_for_user(session, user):
                await ScreenRenderer.render(message, session, user, settings, "F40_offer")
                return
            await MediaService.send_text(message, FB_INTRO, parse_mode="Markdown")
            await MediaService.send_text(message, FB_Q1)
            user.state = "F25_feedback"
            return

        if screen_id == "F40_offer":
            price = settings.practicum_price
            await MediaService.send_text(message, 
                F40_OFFER.format(price=price),
                reply_markup=kb_f40(price),
                parse_mode="Markdown",
            )
            user.state = "F40_offer"
            return

        if screen_id == "H00_home":
            text = await HomeService.build_home_text(session, user, settings)
            await MediaService.send_text(message, 
                text,
                reply_markup=kb_home(
                    show_continue_test=user.consent_at is not None and user.scenario_type is None,
                    show_quest=user.scenario_type is not None,
                ),
            )
            user.state = "H00_home"
            await AnalyticsService.track(session, user, "home_view", {})
            return

        if screen_id == "H00_paid":
            await MediaService.send_text(message, PAID_STUB, parse_mode="Markdown")
            user.state = "H00_paid"
            return

        if screen_id == "P00_start":
            label = SCENARIO_LABELS.get(user.scenario_type or "", "тот, который вы уже заметили")
            await MediaService.send_text(message, 
                P00_START.format(scenario_label=label, paid_path=render_paid_path()),
                reply_markup=kb_p00(),
                parse_mode="Markdown",
            )
            user.state = "P00_start"
            return

        if screen_id == "P01_start":
            await MediaService.send_text(message, 
                P01_START.format(paid_path=render_paid_path()),
                reply_markup=kb_p01_notice(),
                parse_mode="Markdown",
            )
            user.state = "P01_start"
            return

        if screen_id == "A00_finale":
            await MediaService.send_text(message, ALUMNI_STUB, parse_mode="Markdown")
            user.state = "A00_finale"
            return

        await MediaService.send_text(message, 
            "Продолжим с того места, где вы остановились.",
            reply_markup=kb_home(
                show_continue_test=user.consent_at is not None and user.scenario_type is None,
                show_quest=user.scenario_type is not None,
            ),
        )

    @staticmethod
    def _test_question_text(question_id: str) -> str:
        body = TEST_QUESTIONS[question_id]["text"]
        if question_id not in TEST_ORDER:
            return body
        if body.startswith("**Шаг"):
            parts = body.split("\n\n", 1)
            body = parts[1] if len(parts) > 1 else body
        step = TEST_ORDER.index(question_id) + 1
        return f"**Шаг {step} из {len(TEST_ORDER)}**\n\n{body}"

    @staticmethod
    async def _render_test(message: Message, user: User, question_id: str, show_home: bool) -> None:
        question = TEST_QUESTIONS[question_id]
        text = ScreenRenderer._test_question_text(question_id)
        qtype = question["type"]
        user.state = question_id

        if qtype == "scale":
            show_back = question_id != TEST_ORDER[0] and question_id != "T01"
            await MediaService.send_text(message, 
                text,
                reply_markup=kb_scale(question_id, show_back=show_back, show_home=show_home),
                parse_mode="Markdown",
            )
        elif qtype == "text":
            await MediaService.send_text(message, 
                text,
                reply_markup=kb_t08(show_home=show_home),
                parse_mode="Markdown",
            )
        elif qtype == "choice":
            await MediaService.send_text(message, 
                text,
                reply_markup=kb_choice(question_id, question["options"], show_home=show_home),
                parse_mode="Markdown",
            )

    @staticmethod
    async def _render_result(
        message: Message,
        session: AsyncSession,
        user: User,
        settings: Settings,
        screen_id: str,
    ) -> None:
        scenario = screen_id.replace("R00_result_", "")
        answers = await ScoringService.get_answers_map(session, user.id)
        t08 = ScoringService.get_t08_text(answers)
        text = build_result_text(scenario, t08)
        await MediaService.send_text(message, text, parse_mode="Markdown")
        await MediaService.send_contact(message, "after_result")
        user.state = screen_id

        if not user.state_meta.get("test_complete_awarded"):
            await OporyService.award(session, user, 10, "test_complete")
            await MapService.unlock_fragment(session, user, 1)
            gam = await OporyService.ensure_gamification(session, user)
            OporyService.update_discount_eligibility(gam)
            achievement_text = await AchievementService.unlock(session, user, "ACH_01")
            if achievement_text:
                await MediaService.send_text(message, achievement_text, parse_mode="Markdown")
            user.state_meta = {**user.state_meta, "test_complete_awarded": True}

            await AnalyticsService.track(
                session,
                user,
                "result_view",
                {"scenario_type": scenario},
            )
            await AnalyticsService.track(
                session,
                user,
                "test_complete",
                {"scenario_type": scenario},
            )

        await S2Service.mark_flag(user, "exercise_started")
        await ScreenRenderer._render_s2(message, session, user, settings, "F11_q1")

    @staticmethod
    async def _render_s2(
        message: Message,
        session: AsyncSession,
        user: User,
        settings: Settings,
        screen_id: str,
    ) -> None:
        if screen_id == "F10_guide":
            await AnalyticsService.track(session, user, "guide_opened", {})
            await MediaService.send_text(message, GUIDE_TEXT, reply_markup=kb_s2_guide(), parse_mode="Markdown")
            user.state = "F10_guide"
            return

        if screen_id == "F11_intro":
            if await S2Service.mark_flag(user, "exercise_started"):
                await AnalyticsService.track(session, user, "exercise_started", {})
            await MediaService.send_text(message, 
                EXERCISE_INTRO,
                reply_markup=kb_s2_exercise_intro(),
                parse_mode="Markdown",
            )
            user.state = "F11_intro"
            return

        if screen_id.startswith("F11_q"):
            question_n = int(screen_id.replace("F11_q", ""))
            question = EXERCISE_QUESTIONS[question_n]
            pending = S2Service.get_pending_selection(user, question_n)
            await MediaService.send_text(message, 
                question["text"],
                reply_markup=kb_s2_exercise_question(
                    question_n,
                    question["options"],
                    selected=pending["keys"],
                ),
            )
            user.state = screen_id
            return

        if screen_id == "F11_finale":
            first = await S2Service.complete_exercise(session, user)
            if first:
                await OtklikService.send(message, "exercise_complete")
            await ScreenRenderer._render_s2(message, session, user, settings, "F13_meeting")
            return

        if screen_id == "F12_lesson":
            if await S2Service.mark_flag(user, "lesson_opened"):
                await AnalyticsService.track(session, user, "lesson_opened", {})
            await MediaService.send_text(message, LESSON_TEXT, reply_markup=kb_s2_lesson(), parse_mode="Markdown")
            user.state = "F12_lesson"
            return

        if screen_id == "F13_done":
            await MediaService.send_text(
                message,
                F13_DONE,
                reply_markup=kb_f13_insight(),
                parse_mode="Markdown",
            )
            user.state = "F13_done"
            return

        if screen_id == "F13_meeting":
            if (user.state_meta or {}).get("meeting_completed"):
                await ScreenRenderer._render_s2(message, session, user, settings, "F13_done")
                return
            await AnalyticsService.track(session, user, "meeting_started", {})
            gam = await OporyService.ensure_gamification(session, user)
            if gam.quest_started_at is None:
                from datetime import datetime, timezone

                gam.quest_started_at = datetime.now(timezone.utc)
            await MediaService.send_text(message, MEETING_TEXT, reply_markup=kb_s2_meeting())
            user.state = "F13_meeting"
            return

    @staticmethod
    def next_question(current: str) -> str | None:
        if current in TEST_ORDER:
            idx = TEST_ORDER.index(current)
            if idx + 1 >= len(TEST_ORDER):
                return None
            return TEST_ORDER[idx + 1]
        if current in TEST_LEGACY_NEXT:
            return TEST_LEGACY_NEXT[current]
        return TEST_ORDER[0]

    @staticmethod
    def prev_question(current: str) -> str | None:
        if current in TEST_ORDER:
            idx = TEST_ORDER.index(current)
            if idx == 0:
                return None
            return TEST_ORDER[idx - 1]
        return TEST_LEGACY_PREV.get(current)
