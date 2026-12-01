"""Safe, review-first building blocks for moAI's future training pipeline.

This module never reads chats, writes to the database, calls a model, or trains
weights. Callers must pass explicit consent before preparing any user-derived
candidate. Positive ratings may become supervised examples; negative ratings
remain evaluation signals and are never turned into target answers.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

SCHEMA_VERSION = "moai-training-example-v1"
ALLOWED_AGENTS = frozenset({"anna", "mark"})
MAX_PROMPT_CHARS = 4_000
MAX_COMPLETION_CHARS = 6_000

_REDACTIONS = (
    re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{12,}"),
    re.compile(r"(?i)\b(?:api[_ -]?key|token|password|пароль|ключ)\s*[:=]\s*[^\s,;]{6,}"),
    re.compile(r"(?<!\w)(?:\+?\d[\d ()-]{8,}\d)(?!\w)"),
)


def normalize_text(value: Any, limit: int) -> str:
    """Normalize untrusted text and enforce a hard character limit."""
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", value).strip()[:limit]


def redact_sensitive_text(value: str) -> tuple[str, int]:
    """Redact common direct identifiers and credentials before review."""
    redactions = 0
    result = value
    for pattern in _REDACTIONS:
        result, count = pattern.subn("[REDACTED]", result)
        redactions += count
    return result, redactions


def prepare_training_candidate(
    *,
    prompt: Any,
    completion: Any,
    rating: int,
    agent: str,
    consent: bool,
) -> dict[str, Any] | None:
    """Prepare a positive, explicitly consented example for human review.

    A thumbs-down is not a correct target completion, so it is excluded from
    supervised fine-tuning. It can still be counted by aggregate evaluation.
    """
    if consent is not True or rating != 1 or agent not in ALLOWED_AGENTS:
        return None

    clean_prompt = normalize_text(prompt, MAX_PROMPT_CHARS)
    clean_completion = normalize_text(completion, MAX_COMPLETION_CHARS)
    if not clean_prompt or not clean_completion:
        return None

    clean_prompt, prompt_redactions = redact_sensitive_text(clean_prompt)
    clean_completion, completion_redactions = redact_sensitive_text(clean_completion)
    if not clean_prompt.replace("[REDACTED]", "").strip():
        return None
    if not clean_completion.replace("[REDACTED]", "").strip():
        return None

    return {
        "schema_version": SCHEMA_VERSION,
        "agent": agent,
        "prompt": clean_prompt,
        "completion": clean_completion,
        "source": "explicit_positive_feedback",
        "rating": 1,
        "redactions": prompt_redactions + completion_redactions,
        "status": "pending_human_review",
    }


def summarize_feedback(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Return aggregate quality signals without exposing message contents."""
    by_agent: dict[str, Counter[str]] = {}
    for record in records:
        agent = record.get("agent")
        rating = record.get("rating")
        if agent not in ALLOWED_AGENTS or rating not in (-1, 1):
            continue
        counts = by_agent.setdefault(agent, Counter())
        counts["positive" if rating == 1 else "negative"] += 1

    summary: dict[str, Any] = {}
    for agent, counts in sorted(by_agent.items()):
        total = counts["positive"] + counts["negative"]
        summary[agent] = {
            "positive": counts["positive"],
            "negative": counts["negative"],
            "total": total,
            "positive_rate": round(counts["positive"] / total, 4) if total else 0.0,
        }
    return summary
