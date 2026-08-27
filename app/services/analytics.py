from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Event, User


class AnalyticsService:
    @staticmethod
    async def track(
        session: AsyncSession,
        user: User,
        event_name: str,
        payload: dict[str, Any] | None = None,
    ) -> None:
        session.add(
            Event(
                user_id=user.id,
                event_name=event_name,
                payload=payload or {},
            )
        )

    @staticmethod
    async def track_bot_start(
        session: AsyncSession,
        user: User,
        source: str | None,
        resumed: bool,
    ) -> None:
        await AnalyticsService.track(
            session,
            user,
            "bot_start",
            {"source": source, "resumed": resumed, "state": user.state},
        )


class EngagementEvent:
    """Hooks for later visual/sound responses. No game UI yet."""

    FRAGMENT_OPENED = "fragment_opened"
    INSIGHT_FOUND = "insight_found"
    OBSERVATION_SAVED = "observation_saved"
    MODULE_COMPLETED = "module_completed"

    @staticmethod
    async def emit(
        session: AsyncSession,
        user: User,
        event_name: str,
        payload: dict[str, Any] | None = None,
    ) -> None:
        await AnalyticsService.track(session, user, event_name, payload)
