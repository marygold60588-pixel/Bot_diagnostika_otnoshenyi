from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import TestAnswer, User


SCENARIO_PRIORITY = ["anxiety", "earning", "unavailable", "rescuer", "control"]

SCENARIO_LABELS = {
    "anxiety": "Тревога и страх потери",
    "earning": "Заслуживание любви",
    "unavailable": "Притяжение к недоступному",
    "rescuer": "Роль спасательницы",
    "control": "Контроль вместо близости",
}

QUESTION_WEIGHTS: dict[str, dict[str, int]] = {
    "T01": {"anxiety": 1, "earning": 1},
    "T02": {"anxiety": 2, "earning": 2, "unavailable": 2, "rescuer": 2, "control": 2},
    "T03": {"unavailable": 3},
    "T04": {"earning": 3},
    "T05": {"rescuer": 3},
    "T06": {"anxiety": 5},  # ТЗ: тревога +3, страх потери +2 (оба → anxiety)
    "T07": {"earning": 2},
}

OPTION_SCORES = {"A": 0, "B": 1, "C": 2, "D": 3}


class ScoringService:
    @staticmethod
    async def get_answers_map(session: AsyncSession, user_id: int) -> dict[str, str]:
        result = await session.execute(
            select(TestAnswer).where(TestAnswer.user_id == user_id)
        )
        answers: dict[str, str] = {}
        for row in result.scalars():
            answers[row.question_id] = row.value or row.text_value or ""
        return answers

    @staticmethod
    def score_option(value: str | None) -> int:
        if not value:
            return 0
        return OPTION_SCORES.get(value.upper(), 0)

    @staticmethod
    def calculate_scenario(answers: dict[str, str]) -> str:
        scores = {key: 0 for key in SCENARIO_PRIORITY}

        for question_id, weights in QUESTION_WEIGHTS.items():
            points = ScoringService.score_option(answers.get(question_id))
            for scenario, weight in weights.items():
                scores[scenario] += points * weight

        t06 = answers.get("T06", "A")
        t01 = answers.get("T01", "A")
        t09 = answers.get("T09", "")
        if t06 in {"A", "B"} and t01 in {"C", "D"} and t09 == "A":
            scores["control"] += 8

        max_score = max(scores.values())
        for scenario in SCENARIO_PRIORITY:
            if scores[scenario] == max_score:
                return scenario
        return "anxiety"

    @staticmethod
    async def finalize_test(session: AsyncSession, user: User) -> str:
        answers = await ScoringService.get_answers_map(session, user.id)
        scenario = ScoringService.calculate_scenario(answers)
        user.scenario_type = scenario
        user.funnel_status = "diagnosed"
        user.state = f"R00_result_{scenario}"
        return scenario

    @staticmethod
    def get_t08_text(answers: dict[str, str]) -> str | None:
        text = answers.get("T08", "").strip()
        return text or None
