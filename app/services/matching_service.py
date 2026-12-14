"""Explainable NLP-based reciprocal skill matching service.

Uses canonical skill/alias normalization combined with Scikit-learn's
TfidfVectorizer and cosine similarity. This is an explainable similarity
recommendation system (not a trained or supervised ML model).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.services.skill_normalizer import normalize_text, resolve_skill

EXACT_CANONICAL_BASE_SCORE = 0.90
TEXT_SIMILARITY_WEIGHT_ON_EXACT = 0.10
MAX_FUZZY_SCORE = 0.85
MIN_PAIR_THRESHOLD = 0.12


@dataclass(frozen=True)
class SkillItem:
    """Normalized representation of a student's offered or wanted skill."""

    skill_id: int | None
    name: str
    canonical_name: str = ""
    description: str = ""
    proficiency: str = ""

    def __post_init__(self) -> None:
        if not self.canonical_name:
            _, _, canonical = resolve_skill(self.name)
            object.__setattr__(self, "canonical_name", canonical)

    @property
    def canonical_key(self) -> str:
        return normalize_text(self.canonical_name or self.name)

    @property
    def text_representation(self) -> str:
        parts = [self.canonical_name, self.name, self.description]
        return " ".join(p.strip() for p in parts if p and p.strip())


@dataclass(frozen=True)
class StudentProfile:
    """Student profile data consumed by the matching engine."""

    user_id: int
    name: str
    department: str = ""
    bio: str = ""
    is_active: bool = True
    offered_skills: tuple[SkillItem, ...] = field(default_factory=tuple)
    wanted_skills: tuple[SkillItem, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class SkillPairMatch:
    """Single directional skill match between an offered and wanted skill."""

    offered_skill: SkillItem
    wanted_skill: SkillItem
    score: float
    is_exact_canonical: bool


@dataclass(frozen=True)
class MatchRecommendation:
    """Ranked compatibility result between the current student and a candidate."""

    candidate: StudentProfile
    reciprocal_score: float
    score_percent: int
    a_to_b_score: float
    b_to_a_score: float
    is_reciprocal: bool
    a_to_b_matches: tuple[SkillPairMatch, ...]
    b_to_a_matches: tuple[SkillPairMatch, ...]
    explanation: str


def _compute_tfidf_matrix(
    offered: list[SkillItem], wanted: list[SkillItem]
) -> np.ndarray:
    """Compute cosine similarity matrix of shape (len(offered), len(wanted))."""
    offered_texts = [s.text_representation for s in offered]
    wanted_texts = [s.text_representation for s in wanted]
    corpus = offered_texts + wanted_texts

    if not any(t.strip() for t in corpus):
        return np.zeros((len(offered), len(wanted)), dtype=float)

    try:
        vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
        tfidf = vectorizer.fit_transform(corpus)
    except ValueError:
        # Fallback if stop_words="english" leaves an empty vocabulary
        try:
            vectorizer = TfidfVectorizer(stop_words=None, ngram_range=(1, 2))
            tfidf = vectorizer.fit_transform(corpus)
        except ValueError:
            return np.zeros((len(offered), len(wanted)), dtype=float)

    n_off = len(offered)
    off_vecs = tfidf[:n_off]
    want_vecs = tfidf[n_off:]
    return cosine_similarity(off_vecs, want_vecs)


def compute_directional_score(
    offered_skills: Iterable[SkillItem],
    wanted_skills: Iterable[SkillItem],
) -> tuple[float, tuple[SkillPairMatch, ...]]:
    """Compare one student's offered skills against another student's wanted skills.

    Aggregation method:
    - For each wanted skill, find the highest-scoring offered skill.
    - Exact canonical matches receive a 0.90 baseline + up to 0.10 textual bonus.
    - Non-exact matches use TF-IDF cosine similarity capped at 0.85, ignoring
      noise below MIN_PAIR_THRESHOLD (0.12).
    - The directional score combines the strongest match (70% weight) with
      average coverage across all wanted skills (30% weight), keeping single-skill
      strong matches high while rewarding multi-skill overlap.
    """
    offered = list(offered_skills)
    wanted = list(wanted_skills)
    if not offered or not wanted:
        return 0.0, ()

    sim_matrix = _compute_tfidf_matrix(offered, wanted)
    best_per_wanted: list[float] = []
    matched_pairs: list[SkillPairMatch] = []

    for j, want_skill in enumerate(wanted):
        best_score = 0.0
        best_pair: SkillPairMatch | None = None

        for i, off_skill in enumerate(offered):
            text_sim = float(sim_matrix[i, j])
            is_exact = bool(
                off_skill.canonical_key
                and off_skill.canonical_key == want_skill.canonical_key
            )
            if is_exact:
                pair_score = min(
                    1.0,
                    EXACT_CANONICAL_BASE_SCORE
                    + TEXT_SIMILARITY_WEIGHT_ON_EXACT * text_sim,
                )
            else:
                pair_score = min(MAX_FUZZY_SCORE, text_sim)
                if pair_score < MIN_PAIR_THRESHOLD:
                    pair_score = 0.0

            if pair_score > best_score:
                best_score = pair_score
                best_pair = SkillPairMatch(
                    offered_skill=off_skill,
                    wanted_skill=want_skill,
                    score=pair_score,
                    is_exact_canonical=is_exact,
                )

        best_per_wanted.append(best_score)
        if best_pair is not None and best_score > 0.0:
            matched_pairs.append(best_pair)

    if not matched_pairs:
        return 0.0, ()

    max_score = max(best_per_wanted)
    coverage_avg = sum(best_per_wanted) / len(wanted)
    directional = 0.70 * max_score + 0.30 * coverage_avg
    matched_pairs.sort(key=lambda m: m.score, reverse=True)
    return min(1.0, directional), tuple(matched_pairs)


def _format_skill_list(pairs: tuple[SkillPairMatch, ...], use_wanted: bool = True) -> str:
    seen: set[str] = set()
    names: list[str] = []
    for p in pairs:
        label = p.wanted_skill.canonical_name if use_wanted else p.offered_skill.canonical_name
        key = normalize_text(label)
        if key not in seen:
            seen.add(key)
            names.append(label)
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return ", ".join(names[:-1]) + f", and {names[-1]}"


def _build_explanation(
    candidate_name: str,
    a_to_b_matches: tuple[SkillPairMatch, ...],
    b_to_a_matches: tuple[SkillPairMatch, ...],
) -> str:
    a_helps_b = _format_skill_list(a_to_b_matches, use_wanted=True)
    b_helps_a = _format_skill_list(b_to_a_matches, use_wanted=True)

    if a_helps_b and b_helps_a:
        return (
            f"You can help {candidate_name} learn {a_helps_b}, "
            f"and they can help you learn {b_helps_a}."
        )
    if a_helps_b:
        return f"You can help {candidate_name} learn {a_helps_b} (one-way match)."
    if b_helps_a:
        return f"{candidate_name} can help you learn {b_helps_a} (one-way match)."
    return "No direct skill overlap found."


def find_reciprocal_matches(
    current_student: StudentProfile,
    candidates: Iterable[StudentProfile],
    limit: int | None = None,
    include_one_way: bool = True,
) -> list[MatchRecommendation]:
    """Rank candidate students by reciprocal skill compatibility.

    Safeguards:
    - Excludes the current student (self-match prevention).
    - Excludes inactive profiles or profiles with no offered and no wanted skills.
    - Deduplicates candidate user IDs.
    - Always ranks true reciprocal matches above one-way-only matches.
    """
    if not current_student.offered_skills and not current_student.wanted_skills:
        return []

    seen_ids: set[int] = set()
    recommendations: list[MatchRecommendation] = []

    for candidate in candidates:
        if candidate.user_id == current_student.user_id:
            continue
        if candidate.user_id in seen_ids:
            continue
        seen_ids.add(candidate.user_id)

        if not candidate.is_active:
            continue
        if not candidate.offered_skills and not candidate.wanted_skills:
            continue

        a_to_b, a_to_b_matches = compute_directional_score(
            current_student.offered_skills, candidate.wanted_skills
        )
        b_to_a, b_to_a_matches = compute_directional_score(
            candidate.offered_skills, current_student.wanted_skills
        )

        if a_to_b == 0.0 and b_to_a == 0.0:
            continue

        is_reciprocal = a_to_b > 0.0 and b_to_a > 0.0
        if not is_reciprocal and not include_one_way:
            continue

        raw_reciprocal = (a_to_b + b_to_a) / 2.0
        # Penalize one-way matches so reciprocal exchanges rank clearly higher
        effective_score = raw_reciprocal if is_reciprocal else raw_reciprocal * 0.45

        explanation = _build_explanation(
            candidate.name, a_to_b_matches, b_to_a_matches
        )
        recommendations.append(
            MatchRecommendation(
                candidate=candidate,
                reciprocal_score=round(effective_score, 4),
                score_percent=int(round(effective_score * 100)),
                a_to_b_score=round(a_to_b, 4),
                b_to_a_score=round(b_to_a, 4),
                is_reciprocal=is_reciprocal,
                a_to_b_matches=a_to_b_matches,
                b_to_a_matches=b_to_a_matches,
                explanation=explanation,
            )
        )

    recommendations.sort(
        key=lambda r: (r.is_reciprocal, r.reciprocal_score, -r.candidate.user_id),
        reverse=True,
    )

    if limit is not None:
        return recommendations[:limit]
    return recommendations
