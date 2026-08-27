from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import TestAnswer, User
from app.services.analytics import AnalyticsService
from app.services.map import MapService
from app.services.opory import OporyService
from app.services.user import UserService
from app.texts.s2 import EXERCISE_QUESTIONS, MEETING_DISCOVERY


S2_STATES = (
    "F10_guide",
    "F11_intro",
    "F11_q1",
    "F11_q2",
    "F11_q3",
    "F11_q4",
    "F11_finale",
    "F12_lesson",
    "F13_meeting",
    "F13_done",
)


class S2Service:
    EXERCISE_PATH_LAST = 2
    MULTI_QUESTIONS = {1, 2}

    @staticmethod
    def is_other_option(label: str | None) -> bool:
        return (label or "").strip() == "Другое"

    @staticmethod
    def is_multi_question(question_n: int) -> bool:
        return question_n in S2Service.MULTI_QUESTIONS

    @staticmethod
    def parse_exercise_payload(value: str | None, text_value: str | None) -> dict:
        if text_value:
            try:
                data = json.loads(text_value)
                if isinstance(data, dict) and "keys" in data:
                    keys = [str(item) for item in (data.get("keys") or []) if item]
                    other = data.get("other") or None
                    if isinstance(other, str):
                        other = other.strip() or None
                    else:
                        other = None
                    return {"keys": keys, "other": other}
            except (json.JSONDecodeError, TypeError, ValueError):
                pass
            if value:
                return {"keys": [value], "other": (text_value or "").strip() or None}
        if value:
            return {"keys": [value], "other": None}
        return {"keys": [], "other": None}

    @staticmethod
    def get_pending_selection(user: User, question_n: int) -> dict:
        bucket = dict((user.state_meta or {}).get("s2_multi") or {})
        raw = bucket.get(str(question_n)) or {}
        keys = [str(item) for item in (raw.get("keys") or []) if item]
        other = raw.get("other") or None
        if isinstance(other, str):
            other = other.strip() or None
        else:
            other = None
        return {"keys": keys, "other": other}

    @staticmethod
    def set_pending_selection(
        user: User,
        question_n: int,
        keys: list[str],
        other: str | None = None,
    ) -> dict:
        meta = dict(user.state_meta or {})
        bucket = dict(meta.get("s2_multi") or {})
        payload = {
            "keys": list(keys),
            "other": (other or "").strip() or None,
        }
        bucket[str(question_n)] = payload
        meta["s2_multi"] = bucket
        user.state_meta = meta
        return {"keys": payload["keys"], "other": payload["other"]}

    @staticmethod
    def toggle_pending_key(user: User, question_n: int, key: str) -> dict:
        current = S2Service.get_pending_selection(user, question_n)
        keys = list(current["keys"])
        other = current["other"]
        options = EXERCISE_QUESTIONS[question_n]["options"]
        if key in keys:
            keys = [item for item in keys if item != key]
            if S2Service.is_other_option(options.get(key)):
                other = None
        else:
            keys.append(key)
        return S2Service.set_pending_selection(user, question_n, keys, other)

    @staticmethod
    def add_pending_other(user: User, question_n: int, key: str, text: str) -> dict:
        current = S2Service.get_pending_selection(user, question_n)
        keys = list(current["keys"])
        if key not in keys:
            keys.append(key)
        return S2Service.set_pending_selection(user, question_n, keys, text)

    @staticmethod
    async def get_exercise_selection(
        session: AsyncSession,
        user: User,
        question_n: int,
    ) -> dict:
        question = EXERCISE_QUESTIONS[question_n]
        result = await session.execute(
            select(TestAnswer).where(
                TestAnswer.user_id == user.id,
                TestAnswer.question_id == question["id"],
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            return {"keys": [], "other": None}
        return S2Service.parse_exercise_payload(row.value, row.text_value)

    @staticmethod
    def is_s2_state(state: str | None) -> bool:
        return bool(state) and state.startswith("F1")

    @staticmethod
    def resume_or_start(user: User) -> str:
        if user.state_meta.get("meeting_completed"):
            if user.state == "F40_offer":
                return "F40_offer"
            if str(user.state or "").startswith("F13"):
                return "F13_done"
            return "F20_bridge"
        if S2Service.is_s2_state(user.state) and user.state != "F13_done":
            return user.state
        if user.state_meta.get("lesson_opened"):
            return "F13_meeting"
        if user.state_meta.get("exercise_completed"):
            return "F13_meeting"
        return "F11_q1"

    @staticmethod
    def meeting_entry(user: User) -> str:
        if user.state_meta.get("meeting_completed"):
            return "F13_done"
        if user.state_meta.get("lesson_opened") or user.state == "F12_lesson":
            return "F13_meeting"
        if user.state and user.state.startswith("F11"):
            return user.state
        if user.state_meta.get("exercise_completed"):
            return "F13_meeting"
        return S2Service.resume_or_start(user)

    @staticmethod
    def after_observation_screen(user: User) -> str:
        if str(user.state or "").startswith("F13"):
            return "F20_bridge"
        return "H00_home"

    @staticmethod
    async def mark_flag(user: User, key: str) -> bool:
        meta = dict(user.state_meta or {})
        if meta.get(key):
            return False
        meta[key] = True
        user.state_meta = meta
        return True

    @staticmethod
    async def save_exercise_answer(
        session: AsyncSession,
        user: User,
        question_n: int,
        value: str,
        text_value: str | None = None,
        keys: list[str] | None = None,
    ) -> None:
        question = EXERCISE_QUESTIONS[question_n]
        options = question["options"]
        if S2Service.is_multi_question(question_n):
            selected = list(keys) if keys is not None else ([value] if value else [])
            other = None
            if text_value:
                parsed = S2Service.parse_exercise_payload(value, text_value)
                if parsed["keys"] and text_value.strip().startswith("{"):
                    selected = parsed["keys"]
                    other = parsed["other"]
                elif S2Service.is_other_option(options.get(value)):
                    other = (text_value or "").strip() or None
            await S2Service.save_exercise_selection(
                session,
                user,
                question_n,
                selected,
                other,
            )
            return
        await UserService.save_answer(
            session,
            user,
            question["id"],
            value=value,
            text_value=text_value,
        )
        user.state = f"F11_q{question_n}"

    @staticmethod
    async def save_exercise_selection(
        session: AsyncSession,
        user: User,
        question_n: int,
        keys: list[str],
        other: str | None = None,
    ) -> None:
        question = EXERCISE_QUESTIONS[question_n]
        selected = [key for key in keys if key in question["options"]]
        other_text = (other or "").strip() or None
        payload = {"keys": selected, "other": other_text}
        await UserService.save_answer(
            session,
            user,
            question["id"],
            value=selected[0] if selected else None,
            text_value=json.dumps(payload, ensure_ascii=False),
        )
        user.state = f"F11_q{question_n}"

    @staticmethod
    async def complete_exercise(session: AsyncSession, user: User) -> bool:
        first_time = await S2Service.mark_flag(user, "exercise_completed")
        for fragment_id in (1, 2, 3, 4, 5):
            await MapService.unlock_fragment(session, user, fragment_id)
        awarded = False
        if first_time:
            awarded = await OporyService.award_once(session, user, 10, "exercise_complete")
            await AnalyticsService.track(session, user, "exercise_completed", {})
        return awarded

    @staticmethod
    async def complete_meeting(session: AsyncSession, user: User) -> str | None:
        first_time = await S2Service.mark_flag(user, "meeting_completed")
        await MapService.unlock_fragment(session, user, 6)
        gam = await OporyService.ensure_gamification(session, user)
        if first_time:
            await OporyService.award_once(session, user, 5, "meeting_complete")
            await AnalyticsService.track(session, user, "meeting_completed", {})
            if gam.quest_status < 1:
                gam.quest_status = 1
            if gam.quest_started_at is None:
                gam.quest_started_at = datetime.now(timezone.utc)
            discoveries = list(user.state_meta.get("discoveries", []))
            if MEETING_DISCOVERY not in discoveries:
                discoveries.append(MEETING_DISCOVERY)
                meta = dict(user.state_meta or {})
                meta["discoveries"] = discoveries
                user.state_meta = meta
                gam.discoveries_count += 1
            if user.free_completed_at is None:
                user.free_completed_at = datetime.now(timezone.utc)
            return MEETING_DISCOVERY
        return None
