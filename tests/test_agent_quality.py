import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main


def test_response_depth_has_three_distinct_levels():
    concise = main.build_response_depth_prompt("concise", "mark")
    balanced = main.build_response_depth_prompt("balanced", "mark")
    detailed = main.build_response_depth_prompt("detailed", "mark")
    assert "КРАТКИЙ РЕЖИМ" in concise
    assert "ОБЫЧНЫЙ РЕЖИМ" in balanced
    assert "ПОДРОБНЫЙ РЕЖИМ" in detailed
    assert "предпосылки" in detailed
    assert "1–5 предложений" in concise


def test_response_depth_respects_agent_identity():
    anna = main.build_response_depth_prompt("balanced", "anna")
    mark = main.build_response_depth_prompt("balanced", "mark")
    assert "ПРИОРИТЕТ АННЫ" in anna
    assert "ПРИОРИТЕТ МАРКА" in mark
    assert "точность и полнота решения важнее скорости" in anna
    assert "быстрое и понятное решение" in mark


def test_response_depth_prioritizes_explicit_followups_and_uncertainty():
    for agent in ("anna", "mark"):
        prompt = main.build_response_depth_prompt("balanced", agent)
        assert "follow-up" in prompt
        assert "не выдумывай" in prompt
        assert "сохраняй ранее заданные ограничения" in prompt


def test_unknown_response_depth_falls_back_to_balanced_guidance():
    prompt = main.build_response_depth_prompt("unexpected", "mark")
    assert "ОБЫЧНЫЙ РЕЖИМ" in prompt
