"""Skill normalization and canonical alias resolution.

Short skill names like "ML" and "Machine Learning" share no tokens under raw
TF-IDF. This module normalizes user-entered skill names and maps known
aliases/abbreviations to a shared canonical skill name so exact/synonymous
skills match reliably before falling back to TF-IDF cosine similarity.
"""

from __future__ import annotations

import re

# Starter canonical skill table: canonical_name -> aliases (all compared case-insensitively)
CANONICAL_SKILL_ALIASES: dict[str, tuple[str, ...]] = {
    "Python": ("py", "python3", "python programming"),
    "Web Development": ("web dev", "webdev", "web design & dev", "full stack", "fullstack", "frontend & backend"),
    "JavaScript": ("js", "ecmascript", "vanilla js", "node.js", "nodejs"),
    "TypeScript": ("ts",),
    "Machine Learning": ("ml", "machine-learning", "applied ml"),
    "Deep Learning": ("dl", "neural networks", "deep neural networks"),
    "Data Science": ("ds", "data analytics", "data analysis"),
    "Data Structures & Algorithms": ("dsa", "algorithms", "data structures", "competitive programming"),
    "SQL & Databases": ("sql", "mysql", "postgresql", "postgres", "sqlite", "database design", "dbms"),
    "UI/UX Design": ("ui/ux", "ui ux", "ux design", "ui design", "figma", "product design"),
    "React": ("reactjs", "react.js"),
    "Flask": ("flask web", "python flask"),
    "Django": ("django web", "python django"),
    "Java": ("core java", "java programming"),
    "C++": ("cpp", "c plus plus"),
    "Git & GitHub": ("git", "github", "version control"),
    "Public Speaking": ("presentation skills", "oratory", "stage speaking"),
    "Graphic Design": ("photoshop", "illustrator", "canva", "visual design"),
    "Video Editing": ("premiere pro", "after effects", "davinci resolve"),
    "Cloud Computing": ("aws", "azure", "gcp", "cloud"),
    "Cybersecurity": ("infosec", "network security", "ethical hacking"),
    "Mobile App Development": ("android", "ios", "flutter", "react native", "mobile dev"),
    "Excel & Spreadsheets": ("excel", "ms excel", "google sheets", "spreadsheets"),
    "Technical Writing": ("documentation", "academic writing", "content writing"),
}


def _build_alias_lookup() -> dict[str, str]:
    lookup: dict[str, str] = {}
    for canonical, aliases in CANONICAL_SKILL_ALIASES.items():
        lookup[normalize_text(canonical)] = canonical
        for alias in aliases:
            lookup[normalize_text(alias)] = canonical
    return lookup


def normalize_text(text: str) -> str:
    """Lowercase, strip, and collapse internal whitespace."""
    if not text:
        return ""
    cleaned = re.sub(r"\s+", " ", text.strip().lower())
    return cleaned


_ALIAS_LOOKUP = _build_alias_lookup()


def resolve_skill(raw_name: str) -> tuple[str, str, str]:
    """Return (display_name, normalized_name, canonical_name) for a skill string.

    Unmatched free-text skills pass through normalized without forced mapping.
    """
    display_name = re.sub(r"\s+", " ", (raw_name or "").strip())
    normalized_name = normalize_text(display_name)
    canonical_name = _ALIAS_LOOKUP.get(normalized_name, display_name)
    return display_name, normalized_name, canonical_name
