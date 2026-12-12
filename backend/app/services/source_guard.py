"""Enforces "no source, no error flag" in code.

A claim finding may only carry an error verdict (unsupported, contradicted, outdated) when its
evidence cites a real source: an approved fact, an active rule, a built-in policy-pack code or a
workspace term list, each with a non-empty source reference. Otherwise it is routed to a human
reviewer as Needs human review. It is never dropped, so nothing becomes a silent pass.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

ERROR_VERDICTS = frozenset({"unsupported", "contradicted", "outdated"})
# Strict sources are tied to a versioned fact or rule the workspace owns.
STRICT_SOURCE_TYPES = frozenset({"fact", "approved_fact", "active_rule"})
# Grounded sources also include the built-in India starter pack and the workspace term list.
GROUNDED_SOURCE_TYPES = STRICT_SOURCE_TYPES | {"policy_pack", "brand_term_list"}
_INVALID_REFS = frozenset({"", "unknown", "n/a", "none", "null"})

DOWNGRADE_NOTE = (
    " No approved fact or active rule could be cited for this item, so it was sent to human "
    "review instead of being raised as an error."
)


def _has_ref(entry: Mapping[str, Any]) -> bool:
    ref = entry.get("source_ref")
    return isinstance(ref, str) and ref.strip().lower() not in _INVALID_REFS


def has_valid_source(evidence: Iterable[Mapping[str, Any]] | None, *, strict: bool = False) -> bool:
    types = STRICT_SOURCE_TYPES if strict else GROUNDED_SOURCE_TYPES
    return any(
        isinstance(entry, Mapping) and entry.get("type") in types and _has_ref(entry)
        for entry in (evidence or [])
    )


def enforce_source_required(
    verdict: str | None,
    rationale: str,
    evidence: Iterable[Mapping[str, Any]] | None,
) -> tuple[str | None, str, bool]:
    """Return (verdict, rationale, downgraded). Only error verdicts without a source are changed."""
    if verdict in ERROR_VERDICTS and not has_valid_source(evidence):
        return "needs_human_review", (rationale or "").rstrip() + DOWNGRADE_NOTE, True
    return verdict, rationale, False
