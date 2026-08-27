from datetime import datetime, timezone

import pytest

from app.services.scoring import ScoringService
from app.services.user import UserService


@pytest.mark.asyncio
async def test_save_answers_and_progress(session, user):
    for q in [f"T0{i}" for i in range(1, 8)]:
        await UserService.save_answer(session, user, q, value="C")
    await UserService.save_answer(session, user, "T08", text_value="одно и то же")
    await UserService.save_answer(session, user, "T09", value="C")
    await UserService.save_answer(session, user, "T10", value="A")

    answers = await ScoringService.get_answers_map(session, user.id)
    assert len(answers) == 10
    assert answers["T08"] == "одно и то же"
    assert user.state == "T10"


@pytest.mark.asyncio
async def test_finalize_test_sets_scenario(session, user):
    for q in [f"T0{i}" for i in range(1, 7)]:
        await UserService.save_answer(session, user, q, value="A")
    await UserService.save_answer(session, user, "T03", value="D")
    await UserService.save_answer(session, user, "T09", value="B")
    await UserService.save_answer(session, user, "T10", value="D")

    scenario = await ScoringService.finalize_test(session, user)
    assert scenario == "unavailable"
    assert user.funnel_status == "diagnosed"
    assert user.scenario_type == "unavailable"
    assert user.state.startswith("R00_result")
