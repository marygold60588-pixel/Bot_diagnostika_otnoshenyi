from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import DailyLog, User
from app.services.analytics import AnalyticsService
from app.services.opory import OporyService
from app.texts.s2 import (
    DAILY_OBSERVATION,
    DAILY_SAVED,
    DAILY_SKIP_CONFIRM,
    NOTES_EMPTY,
    NOTES_TITLE,
)


class DailyService:
    @staticmethod
    async def _get_today(
        session: AsyncSession,
        user: User,
        kind: str = "observation",
    ) -> DailyLog | None:
        result = await session.execute(
            select(DailyLog).where(
                DailyLog.user_id == user.id,
                DailyLog.log_date == date.today(),
                DailyLog.kind == kind,
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def show_observation(session: AsyncSession, user: User) -> str:
        await AnalyticsService.track(session, user, "daily_observation_opened", {})
        return DAILY_OBSERVATION

    @staticmethod
    async def skip_today(session: AsyncSession, user: User) -> str:
        existing = await DailyService._get_today(session, user)
        if existing is None:
            session.add(
                DailyLog(
                    user_id=user.id,
                    log_date=date.today(),
                    kind="observation",
                    skipped=True,
                )
            )
        return DAILY_SKIP_CONFIRM

    @staticmethod
    async def save_note(session: AsyncSession, user: User, text: str) -> str:
        note = (text or "").strip()[:1000]
        existing = await DailyService._get_today(session, user)
        first_complete = existing is None or existing.skipped
        if existing is None:
            existing = DailyLog(
                user_id=user.id,
                log_date=date.today(),
                kind="observation",
                text=note,
                skipped=False,
            )
            session.add(existing)
        else:
            existing.text = note
            existing.skipped = False
        if first_complete:
            today = date.today().isoformat()
            await OporyService.award_once(
                session,
                user,
                5,
                f"daily_observation:{today}",
            )
            await AnalyticsService.track(session, user, "daily_observation_completed", {})
            from app.services.analytics import EngagementEvent

            await EngagementEvent.emit(
                session,
                user,
                EngagementEvent.OBSERVATION_SAVED,
                {"kind": "observation"},
            )
        return DAILY_SAVED

    @staticmethod
    async def save_module_note(session: AsyncSession, user: User, kind: str, text: str) -> str:
        note = (text or "").strip()[:1000]
        existing = await DailyService._get_today(session, user, kind=kind)
        if existing is None:
            session.add(
                DailyLog(
                    user_id=user.id,
                    log_date=date.today(),
                    kind=kind,
                    text=note,
                    skipped=False,
                )
            )
        else:
            existing.text = note
            existing.skipped = False
        from app.services.analytics import EngagementEvent

        await EngagementEvent.emit(
            session,
            user,
            EngagementEvent.OBSERVATION_SAVED,
            {"kind": kind},
        )
        return note

    @staticmethod
    async def list_notes(session: AsyncSession, user: User) -> str:
        result = await session.execute(
            select(DailyLog)
            .where(
                DailyLog.user_id == user.id,
                DailyLog.skipped.is_(False),
                DailyLog.text.is_not(None),
            )
            .order_by(DailyLog.log_date.desc(), DailyLog.id.desc())
            .limit(20)
        )
        rows = result.scalars().all()
        notes = [row for row in rows if (row.text or "").strip()]
        if not notes:
            return NOTES_EMPTY
        lines = [NOTES_TITLE, ""]
        for row in notes:
            lines.append(f"{row.log_date}: {row.text.strip()}")
            lines.append("")
        return "\n".join(lines).rstrip()

    @staticmethod
    async def show_observation_stub(session: AsyncSession, user: User) -> str:
        return await DailyService.show_observation(session, user)

    @staticmethod
    async def show_task_stub(session: AsyncSession, user: User) -> str:
        return await DailyService.show_observation(session, user)
