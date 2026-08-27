from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import Settings
from app.db.models import Payment, User
from app.services.analytics import AnalyticsService
from app.services.opory import OporyService


class PaymentService:
    """Prodamus integration stub — full implementation in S3."""

    PROVIDER = "prodamus"

    @staticmethod
    async def create_checkout(
        session: AsyncSession,
        user: User,
        settings: Settings,
    ) -> Payment:
        gam = await OporyService.ensure_gamification(session, user)
        OporyService.update_discount_eligibility(gam)
        discount = OporyService.calc_discount_amount(gam, settings.discount_max)
        amount = max(settings.price_floor, settings.practicum_price - discount)
        order_id = f"order_{user.id}_{uuid.uuid4().hex[:12]}"

        payment = Payment(
            user_id=user.id,
            amount=amount,
            provider=PaymentService.PROVIDER,
            order_id=order_id,
            discount_amount=discount,
            status="pending",
            metadata_json={
                "user_id": user.id,
                "telegram_id": user.telegram_id,
                "discount_applied_flag": discount > 0,
            },
        )
        session.add(payment)
        await AnalyticsService.track(
            session,
            user,
            "payment_initiated",
            {"order_id": order_id, "amount": amount, "discount": discount},
        )
        return payment

    @staticmethod
    async def grant_access_idempotent(
        session: AsyncSession,
        user: User,
        payment: Payment,
    ) -> bool:
        if user.funnel_status in {"paid", "active", "alumni"} and user.paid_at:
            payment.status = "paid"
            payment.paid_at = payment.paid_at or datetime.now(timezone.utc)
            return False

        user.funnel_status = "paid"
        user.paid_at = datetime.now(timezone.utc)
        user.state = "P00_start"
        payment.status = "paid"
        payment.paid_at = datetime.now(timezone.utc)

        gam = await OporyService.ensure_gamification(session, user)
        if payment.discount_amount > 0 and not gam.discount_applied:
            gam.discount_applied = True
            gam.opory_spent += payment.discount_amount
            gam.discount_eligible = False

        await AnalyticsService.track(
            session,
            user,
            "payment_success",
            {
                "order_id": payment.order_id,
                "external_id": payment.external_id,
                "amount": payment.amount,
            },
        )
        return True

    @staticmethod
    async def process_webhook_stub(
        session: AsyncSession,
        order_id: str,
        external_id: str,
        status: str,
    ) -> User | None:
        result = await session.execute(
            select(Payment)
            .options(selectinload(Payment.user))
            .where(Payment.order_id == order_id)
        )
        payment = result.scalar_one_or_none()
        if payment is None:
            return None

        payment.external_id = external_id
        user = payment.user
        if user is None:
            return None

        if status == "paid":
            await PaymentService.grant_access_idempotent(session, user, payment)
        elif status in {"failed", "cancelled"}:
            payment.status = status
            await AnalyticsService.track(
                session,
                user,
                "payment_failed",
                {"order_id": order_id, "status": status},
            )
        return user
