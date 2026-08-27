"""DEV/TEST ONLY.

Reset one Telegram account to a new-user state without deleting the User row.
Does not touch other users. Not part of production bot logic.

Usage (from the bot/ directory):

    python -m app.reset_test_user <telegram_id>
    python -m app.reset_test_user <telegram_id> --dry-run
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.db.models import (
    DailyLog,
    Event,
    Feedback,
    OporyTransaction,
    Payment,
    TestAnswer as DiagnosticAnswer,
    User,
    UserGamification,
)
from app.services.opory import DEFAULT_FRAGMENTS

__test__ = False

INITIAL_FUNNEL = "lead"
INITIAL_STATE = "F00_welcome"


@dataclass
class ResetReport:
    telegram_id: int
    found: bool
    dry_run: bool
    user_id: int | None = None
    username: str | None = None
    first_name: str | None = None
    user_before: dict[str, Any] = field(default_factory=dict)
    delete_counts: dict[str, int] = field(default_factory=dict)
    payments: list[dict[str, Any]] = field(default_factory=list)
    gamification_before: dict[str, Any] | None = None
    kept: list[str] = field(default_factory=list)


async def _count(session: AsyncSession, model, user_id: int) -> int:
    result = await session.execute(
        select(func.count()).select_from(model).where(model.user_id == user_id)
    )
    return int(result.scalar_one())


async def collect_report(
    session: AsyncSession,
    telegram_id: int,
    *,
    dry_run: bool,
) -> ResetReport:
    result = await session.execute(select(User).where(User.telegram_id == telegram_id))
    user = result.scalar_one_or_none()
    if user is None:
        return ResetReport(telegram_id=telegram_id, found=False, dry_run=dry_run)

    gam = await session.get(UserGamification, user.id)
    payments_result = await session.execute(
        select(Payment).where(Payment.user_id == user.id).order_by(Payment.id)
    )
    payments = [
        {
            "id": row.id,
            "status": row.status,
            "amount": row.amount,
            "external_id": row.external_id,
            "order_id": row.order_id,
        }
        for row in payments_result.scalars().all()
    ]
    return ResetReport(
        telegram_id=telegram_id,
        found=True,
        dry_run=dry_run,
        user_id=user.id,
        username=user.username,
        first_name=user.first_name,
        user_before={
            "funnel_status": user.funnel_status,
            "state": user.state,
            "current_module": user.current_module,
            "paid_at": str(user.paid_at) if user.paid_at else None,
            "consent_at": str(user.consent_at) if user.consent_at else None,
            "scenario_type": user.scenario_type,
            "free_completed_at": str(user.free_completed_at) if user.free_completed_at else None,
            "alumni_at": str(user.alumni_at) if user.alumni_at else None,
            "state_meta_keys": sorted((user.state_meta or {}).keys()),
        },
        delete_counts={
            "test_answers": await _count(session, DiagnosticAnswer, user.id),
            "daily_logs": await _count(session, DailyLog, user.id),
            "feedback": await _count(session, Feedback, user.id),
            "opory_transactions": await _count(session, OporyTransaction, user.id),
            "events": await _count(session, Event, user.id),
            "payments": len(payments),
        },
        payments=payments,
        gamification_before=None
        if gam is None
        else {
            "opory_balance": gam.opory_balance,
            "opory_spent": gam.opory_spent,
            "quest_status": gam.quest_status,
            "map_fragments": dict(gam.map_fragments or {}),
            "discount_applied": gam.discount_applied,
        },
        kept=[
            "users.id",
            "users.telegram_id",
            "users.username",
            "users.first_name",
            "users.source",
            "users.created_at",
        ],
    )


async def apply_reset(session: AsyncSession, user: User) -> None:
    user_id = user.id
    for model in (DiagnosticAnswer, DailyLog, Feedback, OporyTransaction, Event, Payment):
        await session.execute(delete(model).where(model.user_id == user_id))

    user.funnel_status = INITIAL_FUNNEL
    user.state = INITIAL_STATE
    user.state_meta = {}
    flag_modified(user, "state_meta")
    user.current_module = 0
    user.paid_at = None
    user.consent_at = None
    user.scenario_type = None
    user.free_completed_at = None
    user.alumni_at = None

    gam = await session.get(UserGamification, user_id)
    if gam is not None:
        gam.opory_balance = 0
        gam.opory_spent = 0
        gam.map_fragments = dict(DEFAULT_FRAGMENTS)
        flag_modified(gam, "map_fragments")
        gam.practices_count = 0
        gam.discoveries_count = 0
        gam.return_days = 0
        gam.last_return_date = None
        gam.quest_status = 0
        gam.quest_started_at = None
        gam.discount_eligible = False
        gam.discount_applied = False


async def reset_test_user(
    session: AsyncSession,
    telegram_id: int,
    *,
    dry_run: bool = False,
) -> ResetReport:
    report = await collect_report(session, telegram_id, dry_run=dry_run)
    if not report.found or dry_run:
        return report
    result = await session.execute(select(User).where(User.telegram_id == telegram_id))
    user = result.scalar_one()
    await apply_reset(session, user)
    await session.flush()
    return report


def format_report(report: ResetReport) -> str:
    if not report.found:
        return (
            f"[TEST RESET] user telegram_id={report.telegram_id} not found. "
            "Nothing changed."
        )
    mode = "DRY-RUN (no writes)" if report.dry_run else "APPLY"
    lines = [
        f"[TEST RESET] {mode}",
        f"telegram_id={report.telegram_id}  user.id={report.user_id}  "
        f"@{report.username or '-'}  {report.first_name or '-'}",
        "Keep User row: " + ", ".join(report.kept),
        "Reset User fields to new-user defaults:",
        f"  before: {report.user_before}",
        "  after: funnel_status=lead, state=F00_welcome, state_meta={{}}, "
        "current_module=0, paid_at/consent_at/scenario_type/free_completed_at/alumni_at=NULL",
        f"Gamification before: {report.gamification_before}",
        "  after: opory=0, quest_status=0, map fragments empty, discounts off",
        "Delete rows for this user_id only:",
    ]
    for name, count in report.delete_counts.items():
        lines.append(f"  {name}: {count}")
    if report.payments:
        lines.append("Payments that would be removed (this user only):")
        for item in report.payments:
            lines.append(
                f"  id={item['id']} status={item['status']} amount={item['amount']} "
                f"external_id={item['external_id']!r} order_id={item['order_id']}"
            )
    return "\n".join(lines)


async def _cli(telegram_id: int, dry_run: bool) -> int:
    from app.db.session import SessionLocal

    async with SessionLocal() as session:
        report = await reset_test_user(session, telegram_id, dry_run=dry_run)
        print(format_report(report))
        if not report.found:
            await session.rollback()
            return 1
        if dry_run:
            await session.rollback()
            return 0
        await session.commit()
        print("Done. User row kept. Send /start in Telegram to walk the funnel again.")
        return 0


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="python -m app.reset_test_user",
        description=(
            "DEV/TEST: reset one Telegram user to a new-user state. "
            "Does not delete the User row. Does not touch other users."
        ),
    )
    parser.add_argument("telegram_id", type=int, help="Telegram user id to reset")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be reset/deleted without writing",
    )
    args = parser.parse_args(argv)
    raise SystemExit(asyncio.run(_cli(args.telegram_id, args.dry_run)))


if __name__ == "__main__":
    main(sys.argv[1:])
