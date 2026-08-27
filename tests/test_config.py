import pytest

from app.config import Settings


def test_settings_defaults():
    settings = Settings(
        bot_token="test",
        practicum_price=3900,
        discount_max=400,
        price_floor=3500,
    )
    assert settings.practicum_price == 3900
    assert settings.discount_max == 400
    assert settings.price_floor == 3500
    assert settings.prodamus_secret == ""


def test_no_hardcoded_bot_token_in_repo():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    for path in root.rglob("*.py"):
        if ".venv" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        token_prefix = "1234567890" + ":"
        assert token_prefix not in text
