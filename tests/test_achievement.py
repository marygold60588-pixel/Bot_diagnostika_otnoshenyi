import pytest

from app.services.achievement import AchievementService
from app.services.opory import OporyService


@pytest.mark.asyncio
async def test_ach_01_once(session, user):
    first = await AchievementService.unlock(session, user, "ACH_01")
    second = await AchievementService.unlock(session, user, "ACH_01")
    assert first is not None
    assert second is None
    gam = await OporyService.ensure_gamification(session, user)
    assert gam.discoveries_count == 1
    assert "ACH_01" in user.state_meta["achievements"]
