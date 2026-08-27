import pytest

from app.services.map import MapService
from app.services.opory import OporyService
from app.services.user import UserService


@pytest.mark.asyncio
async def test_map_fragments_unlock_sequence(session, user):
    await MapService.unlock_fragment(session, user, 1)
    gam = await OporyService.ensure_gamification(session, user)
    assert gam.map_fragments["1"] is True
    assert gam.map_fragments["2"] is False

    await UserService.save_answer(session, user, "T08", text_value="повторяется боль")
    await MapService.unlock_fragment(session, user, 2)
    gam = await OporyService.ensure_gamification(session, user)
    assert gam.map_fragments["2"] is True

    await UserService.save_answer(session, user, "T10", value="A")
    await MapService.unlock_fragment(session, user, 3)
    gam = await OporyService.ensure_gamification(session, user)
    assert gam.map_fragments["3"] is True

    done, total = MapService.map_progress(gam)
    assert done == 3
    assert total == 7


@pytest.mark.asyncio
async def test_map_fragment_idempotent(session, user):
    assert await MapService.unlock_fragment(session, user, 1) is True
    assert await MapService.unlock_fragment(session, user, 1) is False
