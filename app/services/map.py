from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User
from app.services.analytics import AnalyticsService
from app.services.opory import OporyService


MAP_TITLES = {
    1: "Что меня притягивает",
    2: "Что я чувствую",
    3: "Чего я боюсь",
    4: "Чего я пытаюсь получить",
    5: "Какую роль занимаю",
    6: "Что повторяю",
    7: "Где могу начать менять сценарий",
}

MAP_NUMBERS = {1: "①", 2: "②", 3: "③", 4: "④", 5: "⑤", 6: "⑥", 7: "⑦"}


class MapService:
    @staticmethod
    async def unlock_fragment(
        session: AsyncSession,
        user: User,
        fragment_id: int,
    ) -> bool:
        gam = await OporyService.ensure_gamification(session, user)
        key = str(fragment_id)
        fragments = dict(gam.map_fragments or {})
        if fragments.get(key):
            return False
        fragments[key] = True
        gam.map_fragments = fragments
        OporyService.update_discount_eligibility(gam)
        await AnalyticsService.track(
            session,
            user,
            "map_fragment_unlock",
            {"fragment_id": fragment_id, "title": MAP_TITLES.get(fragment_id)},
        )
        await AnalyticsService.track(
            session,
            user,
            "map_fragment_opened",
            {"fragment_id": fragment_id, "title": MAP_TITLES.get(fragment_id)},
        )
        from app.services.analytics import EngagementEvent

        await EngagementEvent.emit(
            session,
            user,
            EngagementEvent.FRAGMENT_OPENED,
            {"fragment_id": fragment_id, "title": MAP_TITLES.get(fragment_id)},
        )
        return True

    @staticmethod
    def map_progress(gam) -> tuple[int, int]:
        fragments = gam.map_fragments or {}
        done = sum(1 for i in range(1, 8) if fragments.get(str(i)))
        return done, 7

    @staticmethod
    def render_map_preview(gam, scenario_type: str | None) -> str:
        fragments = gam.map_fragments or {}
        lines = ["**Карта сценария**", ""]
        lines.append(
            "Она собирается постепенно — каждый фрагмент появляется, "
            "когда вы **что-то замечаете** о себе."
        )
        lines.append("")
        for i in range(1, 8):
            title = MAP_TITLES[i]
            mark = MAP_NUMBERS[i]
            if fragments.get(str(i)):
                lines.append(f"{mark} {title}")
            elif i == 7:
                lines.append(f"{mark} 🦪 {title}")
            else:
                lines.append(f"{mark} {title}")
        return "\n".join(lines)
