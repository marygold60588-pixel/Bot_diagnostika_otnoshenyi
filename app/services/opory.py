from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import set_committed_value

from app.db.models import OporyTransaction, User, UserGamification
from app.services.analytics import AnalyticsService


DEFAULT_FRAGMENTS = {str(i): False for i in range(1, 8)}


class OporyService:
    REASONS_ONCE = {
        "test_step": 2,
        "test_complete": 10,
        "achievement": 3,
        "return_day": 1,
        "exercise_complete": 10,
        "meeting_complete": 5,
        "daily_observation": 5,
        "p01_observation": 5,
    }

    @staticmethod
    async def ensure_gamification(session: AsyncSession, user: User) -> UserGamification:
        # AsyncSession cannot lazy-load relationships; load by PK instead of user.gamification.
        gam = await session.get(UserGamification, user.id)
        if gam is None:
            gam = UserGamification(user_id=user.id, map_fragments=dict(DEFAULT_FRAGMENTS))
            session.add(gam)
            await session.flush()
        elif not gam.map_fragments:
            gam.map_fragments = dict(DEFAULT_FRAGMENTS)
        set_committed_value(user, "gamification", gam)
        return gam

    @staticmethod
    async def has_reason(session: AsyncSession, user: User, reason: str) -> bool:
        result = await session.execute(
            select(OporyTransaction.id).where(
                OporyTransaction.user_id == user.id,
                OporyTransaction.reason == reason,
            )
        )
        return result.scalar_one_or_none() is not None

    @staticmethod
    async def award(
        session: AsyncSession,
        user: User,
        amount: int,
        reason: str,
        *,
        track_event: bool = True,
    ) -> int:
        gam = await OporyService.ensure_gamification(session, user)
        gam.opory_balance += amount
        session.add(
            OporyTransaction(
                user_id=user.id,
                amount=amount,
                reason=reason,
                balance_after=gam.opory_balance,
            )
        )
        if track_event:
            await AnalyticsService.track(
                session,
                user,
                "opory_earned",
                {"amount": amount, "reason": reason, "balance": gam.opory_balance},
            )
        return gam.opory_balance

    @staticmethod
    async def award_once(
        session: AsyncSession,
        user: User,
        amount: int,
        reason: str,
        *,
        track_event: bool = True,
    ) -> bool:
        if await OporyService.has_reason(session, user, reason):
            return False
        await OporyService.award(session, user, amount, reason, track_event=track_event)
        return True

    @staticmethod
    async def award_once_per_question(
        session: AsyncSession,
        user: User,
        question_id: str,
    ) -> None:
        awarded: set[str] = set(user.state_meta.get("opory_test_steps", []))
        if question_id in awarded:
            return
        awarded.add(question_id)
        user.state_meta = {**user.state_meta, "opory_test_steps": sorted(awarded)}
        await OporyService.award(session, user, 2, f"test_step:{question_id}")

    @staticmethod
    def calc_discount_amount(gam: UserGamification, discount_max: int) -> int:
        if gam.discount_applied:
            return 0
        if not gam.discount_eligible:
            return 0
        return discount_max

    @staticmethod
    def update_discount_eligibility(gam: UserGamification) -> None:
        if gam.discount_applied:
            gam.discount_eligible = False
            return
        fragments = gam.map_fragments or {}
        map_complete = all(fragments.get(str(i), False) for i in range(1, 8))
        gam.discount_eligible = gam.opory_balance >= 60 or map_complete

    @staticmethod
    async def register_return(session: AsyncSession, user: User) -> None:
        gam = await OporyService.ensure_gamification(session, user)
        today = date.today()
        if gam.last_return_date == today:
            return
        if gam.last_return_date is not None:
            gam.return_days += 1
        else:
            gam.return_days = 1
        gam.last_return_date = today
        await OporyService.award(session, user, 1, f"return_day:{today.isoformat()}")
        await AnalyticsService.track(session, user, "return_day_increment", {"days": gam.return_days})
