# app/learning/reward.py
"""Edit-burden metrics. The reward signal is derived from how much a clinician
must edit a draft: less editing => higher reward. We measure normalized
Levenshtein distance (character level) and section-level match rate."""
from __future__ import annotations

from app.ingest import segment_text


def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost))
        prev = cur
    return prev[-1]


def normalized_edit_distance(a: str, b: str) -> float:
    """0.0 (identical) .. 1.0 (completely different)."""
    if not a and not b:
        return 0.0
    return levenshtein(a, b) / max(len(a), len(b))


def split_sections(md: str) -> dict[str, str]:
    """Split a draft into {section_heading: body}. Reuses Part 1's segmenter."""
    return segment_text(md)


def section_match_rate(draft_sections: dict[str, str],
                       edited_sections: dict[str, str]) -> float:
    """Fraction of draft sections the reviewer left byte-for-byte unchanged."""
    if not draft_sections:
        return 1.0
    unchanged = sum(1 for k, v in draft_sections.items()
                    if edited_sections.get(k) == v)
    return unchanged / len(draft_sections)


def edit_burden(draft_md: str, edited_md: str) -> float:
    """Normalized edit distance between the submitted draft and the edited draft."""
    return normalized_edit_distance(draft_md, edited_md)


def draft_reward(draft_md: str, edited_md: str) -> float:
    """Higher is better: 1.0 means the reviewer changed nothing."""
    return 1.0 - edit_burden(draft_md, edited_md)
