"""Pluggable labelers: something that suggests ONE label for a text.

The endpoint only knows the `Labeler` shape below, so swapping the mock for
Claude later (M5) changes nothing in the endpoint.
"""
from typing import Protocol

from fastapi import HTTPException

from app.config import settings


class Labeler(Protocol):
    name: str  # shown in the audit log and the endpoint reply

    def label(self, text: str, labels: list[str]) -> tuple[str, float]:
        """Return (one of `labels`, confidence between 0 and 1)."""
        ...


# Data for the mock: which words point at which label. Dict order = tie-break order.
KEYWORDS: dict[str, list[str]] = {
    "billing": ["charge", "refund", "invoice", "billed", "payment", "receipt", "fee"],
    "bug": ["crash", "error", "freeze", "froze", "not loading", "stopped loading",
            "does nothing", "wrong numbers", "unreadable"],
    "feature_request": ["would be great", "please add", "can you add", "suggestion",
                        "i'd love", "please consider", "would pay"],
    "account": ["log in", "login", "password", "verification", "two-factor",
                "delete my account", "locked", "workspace"],
}


class MockLabeler:
    """Free and deterministic keyword rules. Used in tests and as the default."""

    name = "mock"

    def label(self, text: str, labels: list[str]) -> tuple[str, float]:
        """YOUR TURN (about 12 lines).

        Hints:
         1. Lower-case the text once: `lowered = text.lower()`.
         2. Loop over KEYWORDS.items(). SKIP a label that is not in `labels`
            (this project may not have it, and we may only return a project label).
         3. hits = how many of that label's keywords appear in `lowered`
            (`kw in lowered`; sum(...) over a generator works well).
         4. Keep the label with the MOST hits. On a tie the earlier one in
            KEYWORDS wins (use `>` not `>=` when comparing, and think why).
         5. If the best has at least 1 hit: return (label, min(0.6 + 0.1 * hits, 0.95)).
         6. Otherwise fall back: "other" if "other" in labels, else labels[0],
            with confidence 0.3.
        """
        lowered = text.lower()
        best_label = None
        best_hits = 0
        for label, keywords in KEYWORDS.items():
            if label not in labels:  # this project doesn't have that label
                continue
            hits = sum(1 for kw in keywords if kw in lowered)
            if hits > best_hits:  # > so on a tie the earlier label stays
                best_label = label
                best_hits = hits
        if best_label is not None:
            return best_label, min(0.6 + 0.1 * best_hits, 0.95)
        fallback = "other" if "other" in labels else labels[0]
        return fallback, 0.3

def get_labeler() -> Labeler:
    """FastAPI dependency: pick the labeler named in the LABELER setting."""
    if settings.labeler == "mock":
        return MockLabeler()
    # settings.labeler can only be "mock" or "claude" (config.py refuses to start otherwise)
    raise HTTPException(status_code=501, detail="the Claude labeler is not built yet (M5)")
