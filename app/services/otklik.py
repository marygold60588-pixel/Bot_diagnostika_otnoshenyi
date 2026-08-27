"""Short visual response after a meaningful action. Not a game reward."""

from __future__ import annotations

from aiogram.types import Message

from app.services.media import MediaService

# Visual language: 🐚 🦪 💎 ✨
# sound: filename in app/media, not sent until an asset exists
OTCLIK = {
    "exercise_complete": {"visual": "🐚 → 🦪", "sound": None},
    "map_fragment": {"visual": "✨", "sound": None},
    "meeting": {"visual": "✨", "sound": None},
    "opory": {"visual": "🦪", "sound": None},
}


class OtklikService:
    @staticmethod
    def visual(kind: str) -> str:
        spec = OTCLIK.get(kind) or OTCLIK["opory"]
        return str(spec["visual"])

    @staticmethod
    def sound_asset(kind: str) -> str | None:
        spec = OTCLIK.get(kind) or {}
        sound = spec.get("sound")
        return str(sound) if sound else None

    @staticmethod
    async def send(message: Message, kind: str) -> None:
        await MediaService.send_text(message, OtklikService.visual(kind))
