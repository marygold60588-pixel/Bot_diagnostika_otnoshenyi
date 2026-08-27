"""Smoke tests for scoring logic — run: python -m pytest tests/test_scoring.py -q"""

from app.services.scoring import ScoringService


def test_anxiety_scenario_high_t06():
    answers = {f"T0{i}": "D" for i in range(1, 8)}
    answers["T09"] = "C"
    answers["T10"] = "A"
    assert ScoringService.calculate_scenario(answers) == "anxiety"


def test_unavailable_scenario():
    answers = {f"T0{i}": "A" for i in range(1, 8)}
    answers["T03"] = "D"
    answers["T09"] = "B"
    answers["T10"] = "D"
    assert ScoringService.calculate_scenario(answers) == "unavailable"


def test_control_override():
    answers = {f"T0{i}": "A" for i in range(1, 8)}
    answers["T01"] = "D"
    answers["T06"] = "A"
    answers["T09"] = "A"
    answers["T10"] = "B"
    assert ScoringService.calculate_scenario(answers) == "control"


def _compressed(**overrides: str) -> dict[str, str]:
    answers = {
        "T01": "A",
        "T03": "A",
        "T04": "A",
        "T05": "A",
        "T06": "A",
        "T08": "повтор",
        "T09": "B",
    }
    answers.update(overrides)
    return answers


def test_compressed_path_still_reaches_all_scenarios():
    assert ScoringService.calculate_scenario(_compressed(T06="D")) == "anxiety"
    assert ScoringService.calculate_scenario(_compressed(T04="D")) == "earning"
    assert ScoringService.calculate_scenario(_compressed(T03="D")) == "unavailable"
    assert ScoringService.calculate_scenario(_compressed(T05="D")) == "rescuer"
    assert ScoringService.calculate_scenario(_compressed(T01="D", T09="A")) == "control"


def test_dropped_questions_do_not_change_compressed_winner():
    base = _compressed(T03="D")
    with_dropped = {**base, "T02": "D", "T07": "D", "T10": "A"}
    assert ScoringService.calculate_scenario(base) == "unavailable"
    assert ScoringService.calculate_scenario(with_dropped) == "unavailable"
