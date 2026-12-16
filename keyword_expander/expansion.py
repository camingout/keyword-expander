"""Iterative keyword expansion using the upstream Keyword Planner MCP tools."""

from __future__ import annotations

import re
import time
from typing import Any, Iterable

from .mcp_client import KeywordPlannerClient


def clean_phrases(text: str) -> list[str]:
    """Split a multiline/comma/semicolon list and preserve first-seen order."""
    parts = re.split(r"[\n\r,;]+", text)
    result: list[str] = []
    seen: set[str] = set()
    for part in parts:
        phrase = " ".join(part.strip().split())
        key = phrase.casefold()
        if phrase and key not in seen:
            seen.add(key)
            result.append(phrase)
    return result


def _batches(items: list[str], size: int) -> Iterable[list[str]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _rows(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if isinstance(payload, dict):
        for key in ("keywords", "results", "ideas", "keywordIdeas"):
            value = payload.get(key)
            if isinstance(value, list):
                return [row for row in value if isinstance(row, dict)]
    return []


def _value(row: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in row:
            return row[key]
    return None


def _normalise_idea(row: dict[str, Any]) -> dict[str, Any] | None:
    keyword = _value(row, "text", "keyword", "keywordText", "searchTerm")
    if not keyword:
        return None
    metrics = _value(row, "keywordIdeaMetrics", "keyword_idea_metrics") or row
    monthly = _value(metrics, "avgMonthlySearches", "avg_monthly_searches")
    monthly_volumes = _value(metrics, "monthlySearchVolumes", "monthly_search_volumes") or []
    low_bid = _value(metrics, "lowTopOfPageBidMicros", "low_top_of_page_bid_micros")
    high_bid = _value(metrics, "highTopOfPageBidMicros", "high_top_of_page_bid_micros")
    return {
        "Ключове слово": str(keyword).strip(),
        "_monthly_search_volumes": monthly_volumes,
        "Середній пошук/міс.": monthly,
        "Конкуренція": _value(metrics, "competition") if _value(metrics, "competition") is not None else _value(row, "competition"),
        "Індекс конкуренції": _value(metrics, "competitionIndex", "competition_index") if _value(metrics, "competitionIndex", "competition_index") is not None else _value(row, "competitionIndex", "competition_index"),
        "Ставка низька": _micros_to_currency(low_bid),
        "Ставка висока": _micros_to_currency(high_bid),
    }


def _micros_to_currency(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return round(float(value) / 1_000_000, 2)
    except (TypeError, ValueError):
        return None


def expand_keywords(
    seeds: list[str],
    depth: int,
    batch_size: int,
    progress=None,
    language: str = "uk",
    geo_target_constants: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Expand seed phrases recursively, deduplicate, then return idea metrics."""
    known = {phrase.casefold() for phrase in seeds}
    frontier = list(seeds)
    collected: dict[str, dict[str, Any]] = {}
    total_calls = 0

    with KeywordPlannerClient() as client:
        for level in range(1, depth + 1):
            next_frontier: list[str] = []
            batches = list(_batches(frontier, batch_size))
            for batch in batches:
                payload = client.call_tool(
                    "generate_keyword_ideas",
                    {
                        "seed_keywords": batch,
                        "include_monthly_volumes": True,
                        "language": language,
                        "geo_target_constants": geo_target_constants if geo_target_constants is not None else ["UA"],
                        "limit": 100,
                    },
                )
                total_calls += 1
                for raw in _rows(payload):
                    idea = _normalise_idea(raw)
                    if not idea:
                        continue
                    phrase = idea["Ключове слово"]
                    key = phrase.casefold()
                    if key in known:
                        continue
                    known.add(key)
                    idea["Рівень"] = level
                    collected[key] = idea
                    next_frontier.append(phrase)
                if progress:
                    progress(level, total_calls, len(collected))
                time.sleep(0.05)
            frontier = next_frontier
            if not frontier:
                break

    return list(collected.values())
