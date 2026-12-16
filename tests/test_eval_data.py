"""Eval dataset integrity and expansion checks."""

import json
from collections import Counter
from pathlib import Path

from tags import normalize_tags

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    return json.loads((ROOT / "eval" / name).read_text(encoding="utf-8"))


def seed_titles():
    posts = json.loads((ROOT / "seed" / "posts.json").read_text(encoding="utf-8"))
    return {post["title"] for post in posts}


def test_retrieval_eval_has_enough_balanced_questions():
    questions = load("questions.json")
    titles = seed_titles()

    assert len(questions) >= 50
    splits = Counter(q.get("split", "tune") for q in questions)
    assert splits["tune"] >= 20 and splits["heldout"] >= 20

    texts = [q["question"].strip().lower() for q in questions]
    assert len(texts) == len(set(texts)), "duplicate retrieval questions"

    for question in questions:
        expected = question.get("expected")
        if expected:
            assert any(expected in title for title in titles), question
        else:
            assert question.get("label") == "unrelated", question


def test_duplicate_pairs_expanded_and_valid():
    pairs = load("duplicate_pairs.json")
    titles = seed_titles()

    assert len(pairs) >= 60
    labels = Counter(pair["label"] for pair in pairs)
    assert labels["duplicate"] >= 20
    assert labels["similar"] >= 20
    assert labels["none"] >= 20
    assert len({pair["id"] for pair in pairs}) == len(pairs)
    for pair in pairs:
        assert pair["query_title"].strip()
        if pair["label"] in {"duplicate", "similar"}:
            expected = pair["expected_post"]
            assert expected and any(expected in title for title in titles), pair
        else:
            assert pair.get("expected_post") is None, pair


def test_tag_eval_cases_are_valid():
    cases = load("tag_questions.json")
    titles = seed_titles()

    assert len(cases) >= 8
    for case in cases:
        assert case["title"] in titles, case
        expected = set(normalize_tags(case["expected_tags"]))
        acceptable = set(normalize_tags(case["acceptable_tags"]))
        must_not = set(normalize_tags(case.get("must_not") or []))
        assert expected
        assert expected <= acceptable
        assert not (expected & must_not)


def test_agent_eval_cases_exist():
    cases = load("agent_questions.json")
    assert len(cases) >= 5
    for case in cases:
        assert case["question"].strip()
