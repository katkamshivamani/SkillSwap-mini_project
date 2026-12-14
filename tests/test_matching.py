"""Unit tests for the TF-IDF + cosine similarity reciprocal matching engine."""

from __future__ import annotations

from app.services.matching_service import (
    SkillItem,
    StudentProfile,
    compute_directional_score,
    find_reciprocal_matches,
)


def test_exact_reciprocal_match():
    alice = StudentProfile(
        user_id=1,
        name="Alice",
        offered_skills=(SkillItem(1, "Python", description="Flask and scripting"),),
        wanted_skills=(SkillItem(2, "Web Development", description="HTML CSS JS"),),
    )
    bob = StudentProfile(
        user_id=2,
        name="Bob",
        offered_skills=(SkillItem(2, "Web Development", description="HTML CSS JS"),),
        wanted_skills=(SkillItem(1, "Python", description="Backend automation"),),
    )
    results = find_reciprocal_matches(alice, [bob])
    assert len(results) == 1
    match = results[0]
    assert match.is_reciprocal is True
    assert match.score_percent >= 90
    assert "Python" in match.explanation
    assert "Web Development" in match.explanation


def test_alias_synonym_match_ml_and_web_dev():
    student_a = StudentProfile(
        user_id=1,
        name="Aarav",
        offered_skills=(SkillItem(1, "ML"),),
        wanted_skills=(SkillItem(2, "Web Dev"),),
    )
    student_b = StudentProfile(
        user_id=2,
        name="Meera",
        offered_skills=(SkillItem(3, "Web Development"),),
        wanted_skills=(SkillItem(4, "Machine Learning"),),
    )
    results = find_reciprocal_matches(student_a, [student_b])
    assert len(results) == 1
    assert results[0].is_reciprocal is True
    assert results[0].score_percent >= 90


def test_partial_tfidf_text_similarity_without_exact_canonical_match():
    offered = [SkillItem(10, "Statistical Modeling", description="regression classification scikit-learn")]
    wanted = [SkillItem(11, "Predictive Analytics", description="regression and classification modeling")]
    score, pairs = compute_directional_score(offered, wanted)
    assert 0.12 <= score <= 0.85
    assert len(pairs) == 1
    assert pairs[0].is_exact_canonical is False


def test_no_overlap_returns_empty():
    alice = StudentProfile(
        user_id=1,
        name="Alice",
        offered_skills=(SkillItem(1, "Python"),),
        wanted_skills=(SkillItem(2, "SQL & Databases"),),
    )
    carol = StudentProfile(
        user_id=3,
        name="Carol",
        offered_skills=(SkillItem(3, "Guitar"),),
        wanted_skills=(SkillItem(4, "Photography"),),
    )
    assert find_reciprocal_matches(alice, [carol]) == []


def test_empty_skills_handled_safely():
    empty_user = StudentProfile(user_id=1, name="Empty")
    other = StudentProfile(
        user_id=2,
        name="Other",
        offered_skills=(SkillItem(1, "Python"),),
        wanted_skills=(SkillItem(2, "Java"),),
    )
    assert find_reciprocal_matches(empty_user, [other]) == []
    assert find_reciprocal_matches(other, [empty_user]) == []


def test_self_inactive_and_duplicate_candidates_excluded():
    alice = StudentProfile(
        user_id=1,
        name="Alice",
        offered_skills=(SkillItem(1, "Python"),),
        wanted_skills=(SkillItem(2, "Java"),),
    )
    inactive_bob = StudentProfile(
        user_id=2,
        name="Bob",
        is_active=False,
        offered_skills=(SkillItem(2, "Java"),),
        wanted_skills=(SkillItem(1, "Python"),),
    )
    active_carol = StudentProfile(
        user_id=3,
        name="Carol",
        offered_skills=(SkillItem(2, "Java"),),
        wanted_skills=(SkillItem(1, "Python"),),
    )
    results = find_reciprocal_matches(
        alice, [alice, inactive_bob, active_carol, active_carol]
    )
    assert [r.candidate.user_id for r in results] == [3]


def test_reciprocal_ranks_above_one_way_match():
    alice = StudentProfile(
        user_id=1,
        name="Alice",
        offered_skills=(SkillItem(1, "Python"),),
        wanted_skills=(SkillItem(2, "Web Development"),),
    )
    one_way = StudentProfile(
        user_id=2,
        name="OneWay",
        offered_skills=(SkillItem(2, "Web Development"),),
        wanted_skills=(SkillItem(3, "Guitar"),),
    )
    reciprocal = StudentProfile(
        user_id=3,
        name="Reciprocal",
        offered_skills=(SkillItem(2, "Web Development"),),
        wanted_skills=(SkillItem(1, "Python"),),
    )
    results = find_reciprocal_matches(alice, [one_way, reciprocal])
    assert len(results) == 2
    assert results[0].candidate.user_id == 3
    assert results[0].is_reciprocal is True
    assert results[1].candidate.user_id == 2
    assert results[1].is_reciprocal is False
