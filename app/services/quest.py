from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User
from app.services.analytics import AnalyticsService
from app.services.s2 import S2Service


class QuestService:
    @staticmethod
    def next_screen(user: User) -> str:
        return S2Service.resume_or_start(user)

    @staticmethod
    async def show_offer(session: AsyncSession, user: User) -> str:
        await AnalyticsService.track(session, user, "quest_offer_shown", {})
        return S2Service.resume_or_start(user)

    @staticmethod
    async def start_quest_stub(session: AsyncSession, user: User) -> str:
        await AnalyticsService.track(session, user, "quest_started", {})
        return S2Service.resume_or_start(user)
