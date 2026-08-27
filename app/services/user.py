from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import TestAnswer, User
from app.services.opory import OporyService


class UserService:
    @staticmethod
    async def get_or_create(
        session: AsyncSession,
        telegram_id: int,
        username: str | None,
        first_name: str | None,
        source: str | None = None,
    ) -> tuple[User, bool]:
        result = await session.execute(
            select(User)
            .options(selectinload(User.gamification))
            .where(User.telegram_id == telegram_id)
        )
        user = result.scalar_one_or_none()
        if user:
            if username:
                user.username = username
            if first_name:
                user.first_name = first_name
            return user, False

        user = User(
            telegram_id=telegram_id,
            username=username,
            first_name=first_name,
            source=source,
            funnel_status="lead",
            state="F00_welcome",
            state_meta={},
        )
        session.add(user)
        await session.flush()
        await OporyService.ensure_gamification(session, user)
        return user, True

    @staticmethod
    def resolve_resume_state(user: User) -> str:
        if user.funnel_status == "alumni":
            return "A00_finale"
        if user.funnel_status in {"paid", "active"}:
            if user.state in {"P00_start", "P01_start"}:
                return user.state
            return "H00_paid" if user.current_module else "P00_start"
        if user.state == "R00_bridge":
            return "R00_bridge"
        if user.state in {"F20_bridge", "F25_feedback", "F40_offer"}:
            return user.state
        if user.state.startswith("F1"):
            if (user.state_meta or {}).get("meeting_completed") and str(user.state).startswith("F13"):
                return "F13_done"
            return user.state
        if user.scenario_type:
            return "H00_home"
        if user.state.startswith("T"):
            return user.state
        if user.consent_at:
            return user.state if user.state not in {"F00_welcome"} else "H00_home"
        return user.state or "F00_welcome"

    @staticmethod
    async def save_answer(
        session: AsyncSession,
        user: User,
        question_id: str,
        value: str | None = None,
        text_value: str | None = None,
    ) -> None:
        result = await session.execute(
            select(TestAnswer).where(
                TestAnswer.user_id == user.id,
                TestAnswer.question_id == question_id,
            )
        )
        answer = result.scalar_one_or_none()
        if answer is None:
            answer = TestAnswer(
                user_id=user.id,
                question_id=question_id,
                value=value,
                text_value=text_value,
            )
            session.add(answer)
        else:
            answer.value = value
            answer.text_value = text_value
        user.state = question_id
