from datetime import date, datetime, timezone

import pytest
from sqlalchemy import func, select

from app.db.models import (
    DailyLog,
    Event,
    Feedback,
    OporyTransaction,
    Payment,
    User,
    UserGamification,
)
from app.reset_test_user import reset_test_user
from app.services.opory import DEFAULT_FRAGMENTS, OporyService
from app.services.user import UserService


async def _seed_progress(session, user: User, *, order_suffix: str) -> None:
    from app.db.models import TestAnswer as AnswerRow

    user.funnel_status = "paid"
    user.state = "P01_start"
    user.state_meta = {
        "meeting_completed": True,
        "exercise_completed": True,
        "exercise_started": True,
        "lesson_opened": True,
        "achievements": ["ACH_01"],
        "phone": "+79990000000",
    }
    user.current_module = 1
    user.paid_at = datetime.now(timezone.utc)
    user.consent_at = datetime.now(timezone.utc)
    user.scenario_type = "earning"
    user.free_completed_at = datetime.now(timezone.utc)
    user.alumni_at = None

    gam = await OporyService.ensure_gamification(session, user)
    gam.opory_balance = 42
    gam.opory_spent = 10
    gam.map_fragments = {str(i): True for i in range(1, 8)}
    gam.quest_status = 3
    gam.quest_started_at = datetime.now(timezone.utc)
    gam.discount_applied = True
    gam.practices_count = 2
    gam.discoveries_count = 1
    gam.return_days = 4
    gam.last_return_date = date.today()

    session.add(AnswerRow(user_id=user.id, question_id="T01", value="A"))
    session.add(
        DailyLog(
            user_id=user.id,
            log_date=date.today(),
            kind="observation",
            text="note",
        )
    )
    session.add(
        Feedback(
            user_id=user.id,
            username=user.username,
            first_name=user.first_name,
            free_completed=True,
            useful="ok",
            improve="less text",
            continue_intent="yes",
            rating=5,
            bot_state="F25_feedback",
        )
    )
    session.add(
        OporyTransaction(
            user_id=user.id,
            amount=10,
            reason="exercise_complete",
            balance_after=42,
        )
    )
    session.add(Event(user_id=user.id, event_name="meeting_completed", payload={}))
    session.add(
        Payment(
            user_id=user.id,
            amount=3900,
            order_id=f"order_{user.id}_{order_suffix}",
            status="pending",
        )
    )
    await session.flush()


@pytest.mark.asyncio
async def test_reset_unknown_telegram_id(session):
    report = await reset_test_user(session, 999999999, dry_run=False)
    assert report.found is False


@pytest.mark.asyncio
async def test_reset_dry_run_does_not_write(session, user):
    await _seed_progress(session, user, order_suffix="dry")
    await session.commit()

    report = await reset_test_user(session, user.telegram_id, dry_run=True)
    assert report.found is True
    assert report.dry_run is True
    assert report.delete_counts["feedback"] == 1
    assert report.delete_counts["payments"] == 1

    await session.refresh(user)
    assert user.funnel_status == "paid"
    assert user.state == "P01_start"
    assert user.paid_at is not None
    assert (await session.execute(select(func.count()).select_from(Feedback))).scalar_one() == 1
    assert (await session.execute(select(func.count()).select_from(Payment))).scalar_one() == 1


@pytest.mark.asyncio
async def test_reset_keeps_user_row_and_isolates_other_user(session, user):
    other, _ = await UserService.get_or_create(
        session,
        telegram_id=777001,
        username="other",
        first_name="Other",
        source="src_direct",
    )
    await session.flush()
    await _seed_progress(session, user, order_suffix="target")
    await _seed_progress(session, other, order_suffix="other")
    await session.commit()
    kept_id = user.id
    kept_telegram = user.telegram_id
    kept_source = user.source

    report = await reset_test_user(session, user.telegram_id, dry_run=False)
    await session.commit()
    assert report.found is True
    assert report.dry_run is False

    await session.refresh(user)
    assert user.id == kept_id
    assert user.telegram_id == kept_telegram
    assert user.username == "testuser"
    assert user.first_name == "Test"
    assert user.source == kept_source
    assert user.funnel_status == "lead"
    assert user.state == "F00_welcome"
    assert user.state_meta == {}
    assert user.current_module == 0
    assert user.paid_at is None
    assert user.consent_at is None
    assert user.scenario_type is None
    assert user.free_completed_at is None
    assert user.alumni_at is None

    gam = await session.get(UserGamification, user.id)
    assert gam is not None
    assert gam.opory_balance == 0
    assert gam.opory_spent == 0
    assert gam.quest_status == 0
    assert gam.quest_started_at is None
    assert gam.discount_applied is False
    assert gam.discount_eligible is False
    assert gam.map_fragments == dict(DEFAULT_FRAGMENTS)
    assert gam.practices_count == 0
    assert gam.discoveries_count == 0
    assert gam.return_days == 0
    assert gam.last_return_date is None

    async def _count(model, user_id: int) -> int:
        result = await session.execute(
            select(func.count()).select_from(model).where(model.user_id == user_id)
        )
        return int(result.scalar_one())

    from app.db.models import TestAnswer as AnswerRow

    for model in (AnswerRow, DailyLog, Feedback, OporyTransaction, Event, Payment):
        assert await _count(model, user.id) == 0
        assert await _count(model, other.id) == 1

    await session.refresh(other)
    assert other.funnel_status == "paid"
    assert other.state == "P01_start"
    assert other.paid_at is not None
    other_gam = await session.get(UserGamification, other.id)
    assert other_gam.opory_balance == 42
    assert other_gam.quest_status == 3

    still = await session.get(User, kept_id)
    assert still is not None
    assert (await session.execute(select(func.count()).select_from(User))).scalar_one() == 2
