import pytest

from app.services.payment import PaymentService
from app.services.user import UserService


@pytest.mark.asyncio
async def test_payment_provider_prodamus(session, user, settings):
    payment = await PaymentService.create_checkout(session, user, settings)
    assert payment.provider == "prodamus"
    assert payment.status == "pending"
    assert payment.amount == 3900


@pytest.mark.asyncio
async def test_payment_idempotent_grant(session, user, settings):
    payment = await PaymentService.create_checkout(session, user, settings)
    payment.order_id = "order_test_1"
    session.add(payment)
    await session.flush()

    granted1 = await PaymentService.grant_access_idempotent(session, user, payment)
    granted2 = await PaymentService.grant_access_idempotent(session, user, payment)
    assert granted1 is True
    assert granted2 is False
    assert user.funnel_status == "paid"
    assert user.paid_at is not None


@pytest.mark.asyncio
async def test_payment_webhook_stub(session, user, settings):
    payment = await PaymentService.create_checkout(session, user, settings)
    await session.flush()

    result_user = await PaymentService.process_webhook_stub(
        session,
        order_id=payment.order_id,
        external_id="pay_123",
        status="paid",
    )
    assert result_user is not None
    assert result_user.funnel_status == "paid"
    assert payment.external_id == "pay_123"
