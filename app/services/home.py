from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models import User
from app.services.map import MapService
from app.services.opory import OporyService


class HomeService:
    @staticmethod
    async def build_home_text(session: AsyncSession, user: User, settings: Settings) -> str:
        gam = await OporyService.ensure_gamification(session, user)
        await OporyService.register_return(session, user)
        OporyService.update_discount_eligibility(gam)

        map_done, map_total = MapService.map_progress(gam)
        name = user.first_name or "друг"
        meetings = min(int(gam.quest_status or 0), 7)

        lines = [
            name,
            "",
            f"🦪 Опоры: {gam.opory_balance}",
            f"🐚 Карта сценария: {map_done}/{map_total}",
            f"✨ Встречи с собой: {meetings}/7",
            f"💎 Открытия: {gam.discoveries_count}",
            "",
            "Сегодня:",
            "",
            "[ Моё наблюдение ]",
            "[ Моя встреча ]",
            "[ Моя карта ]",
            "[ Мои записи ]",
        ]

        if user.consent_at and user.scenario_type is None and user.state.startswith("T"):
            lines.append("")
            lines.append("▶ Продолжить диагностику — кнопка ниже")

        return "\n".join(lines)
