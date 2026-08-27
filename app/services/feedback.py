from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Feedback, User


class FeedbackService:
    @staticmethod
    def parse_phone(text: str) -> str | None:
        raw = (text or "").strip()
        if not raw:
            return None
        if re.search(r"[A-Za-zА-Яа-яЁё]", raw):
            return None
        digits = re.sub(r"\D", "", raw)
        if len(digits) < 10 or len(digits) > 15:
            return None
        if digits.startswith("8") and len(digits) == 11:
            digits = "7" + digits[1:]
        return "+" + digits

    @staticmethod
    async def has_for_user(session: AsyncSession, user: User) -> bool:
        result = await session.execute(
            select(Feedback.id).where(Feedback.user_id == user.id).limit(1)
        )
        return result.scalar_one_or_none() is not None

    @staticmethod
    async def save(
        session: AsyncSession,
        user: User,
        *,
        useful: str,
        improve: str,
        continue_intent: str,
        rating: int,
        phone: str | None = None,
    ) -> Feedback:
        meta = user.state_meta or {}
        row = Feedback(
            user_id=user.id,
            username=user.username,
            first_name=user.first_name,
            phone=phone,
            free_completed=bool(
                user.free_completed_at or meta.get("meeting_completed")
            ),
            useful=useful,
            improve=improve,
            continue_intent=continue_intent,
            rating=rating,
            bot_state=user.state,
        )
        session.add(row)
        await session.flush()
        return row
