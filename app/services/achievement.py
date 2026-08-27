"""Stub — full implementation in S4."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User
from app.services.analytics import AnalyticsService
from app.services.opory import OporyService


ACHIEVEMENTS = {
    "ACH_01": "Я назвала свой сценарий",
    "ACH_P01": "Я заметила первый механизм",
}


class AchievementService:
    @staticmethod
    async def unlock(
        session: AsyncSession,
        user: User,
        achievement_id: str,
    ) -> str | None:
        unlocked: set[str] = set(user.state_meta.get("achievements", []))
        if achievement_id in unlocked:
            return None
        unlocked.add(achievement_id)
        user.state_meta = {**user.state_meta, "achievements": sorted(unlocked)}
        gam = await OporyService.ensure_gamification(session, user)
        gam.discoveries_count += 1
        await OporyService.award(session, user, 3, f"achievement:{achievement_id}")
        await AnalyticsService.track(
            session,
            user,
            "achievement_unlock",
            {"achievement_id": achievement_id},
        )
        from app.services.analytics import EngagementEvent

        await EngagementEvent.emit(
            session,
            user,
            EngagementEvent.INSIGHT_FOUND,
            {"achievement_id": achievement_id},
        )
        title = ACHIEVEMENTS.get(achievement_id, achievement_id)
        return (
            f"✨ **Открытие**\n"
            f"*«{title}»*\n\n"
            "Это не медаль. Это момент, когда вы **увидели** — "
            "а не только прожили на автомате."
        )
