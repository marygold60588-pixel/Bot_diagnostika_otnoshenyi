import pytest

from app.services.user import UserService


@pytest.mark.parametrize(
    ("funnel", "state", "consent", "scenario", "expected"),
    [
        ("lead", "F00_welcome", False, None, "F00_welcome"),
        ("lead", "F01_value", False, None, "F01_value"),
        ("engaged", "T05", True, None, "T05"),
        ("engaged", "R00_bridge", True, "anxiety", "R00_bridge"),
        ("diagnosed", "F11_q2", True, "anxiety", "F11_q2"),
        ("diagnosed", "F13_done", True, "earning", "F13_done"),
        ("diagnosed", "F20_bridge", True, "earning", "F20_bridge"),
        ("diagnosed", "F25_feedback", True, "earning", "F25_feedback"),
        ("diagnosed", "F40_offer", True, "earning", "F40_offer"),
        ("diagnosed", "H00_home", True, "earning", "H00_home"),
        ("paid", "P00_start", True, "anxiety", "P00_start"),
        ("paid", "P01_start", True, "anxiety", "P01_start"),
        ("alumni", "A00_finale", True, "anxiety", "A00_finale"),
    ],
)
def test_resolve_resume_state(funnel, state, consent, scenario, expected):
    from datetime import datetime, timezone

    from app.db.models import User

    user = User(
        telegram_id=1,
        funnel_status=funnel,
        state=state,
        scenario_type=scenario,
        consent_at=datetime.now(timezone.utc) if consent else None,
    )
    assert UserService.resolve_resume_state(user) == expected
