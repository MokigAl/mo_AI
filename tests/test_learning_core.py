import learning_core


def test_candidate_requires_explicit_consent():
    assert learning_core.prepare_training_candidate(
        prompt="Explain this", completion="A clear explanation", rating=1,
        agent="anna", consent=False,
    ) is None


def test_only_positive_feedback_becomes_supervised_candidate():
    assert learning_core.prepare_training_candidate(
        prompt="Explain this", completion="Not helpful", rating=-1,
        agent="anna", consent=True,
    ) is None


def test_candidate_is_redacted_and_requires_human_review():
    candidate = learning_core.prepare_training_candidate(
        prompt="Email me at motya@example.com",
        completion="Use this API key: sk_test_123456789012345",
        rating=1, agent="mark", consent=True,
    )
    assert candidate is not None
    assert "motya@example.com" not in candidate["prompt"]
    assert "sk_test_123456789012345" not in candidate["completion"]
    assert candidate["redactions"] >= 2
    assert candidate["status"] == "pending_human_review"
    assert candidate["source"] == "explicit_positive_feedback"


def test_invalid_agent_and_empty_text_are_rejected():
    assert learning_core.prepare_training_candidate(
        prompt="Question", completion="Answer", rating=1,
        agent="unknown", consent=True,
    ) is None
    assert learning_core.prepare_training_candidate(
        prompt=" ", completion="Answer", rating=1,
        agent="anna", consent=True,
    ) is None


def test_feedback_summary_is_aggregate_and_agent_isolated():
    result = learning_core.summarize_feedback([
        {"agent": "anna", "rating": 1, "content": "private text"},
        {"agent": "anna", "rating": -1},
        {"agent": "mark", "rating": 1},
        {"agent": "unknown", "rating": 1},
        {"agent": "mark", "rating": 0},
    ])
    assert result == {
        "anna": {"positive": 1, "negative": 1, "total": 2, "positive_rate": 0.5},
        "mark": {"positive": 1, "negative": 0, "total": 1, "positive_rate": 1.0},
    }
    assert "private text" not in str(result)


def test_text_limits_are_enforced():
    candidate = learning_core.prepare_training_candidate(
        prompt="p" * 5000, completion="c" * 7000,
        rating=1, agent="anna", consent=True,
    )
    assert len(candidate["prompt"]) <= learning_core.MAX_PROMPT_CHARS
    assert len(candidate["completion"]) <= learning_core.MAX_COMPLETION_CHARS
