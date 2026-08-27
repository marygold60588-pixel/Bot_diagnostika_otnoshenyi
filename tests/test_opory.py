import pytest

from app.services.opory import OporyService


@pytest.mark.asyncio
async def test_opory_awarded_once_per_question(session, user):
    await OporyService.award_once_per_question(session, user, "T01")
    await OporyService.award_once_per_question(session, user, "T01")
    gam = await OporyService.ensure_gamification(session, user)
    assert gam.opory_balance == 2
    assert user.state_meta["opory_test_steps"] == ["T01"]


@pytest.mark.asyncio
async def test_opory_all_test_steps(session, user):
    for q in [f"T0{i}" for i in range(1, 8)] + ["T09", "T10"]:
        await OporyService.award_once_per_question(session, user, q)
    gam = await OporyService.ensure_gamification(session, user)
    assert gam.opory_balance == 18
