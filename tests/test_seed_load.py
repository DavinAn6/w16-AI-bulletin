"""seed 적재: 날짜 shift와 중복 방지 (D + E)."""

from datetime import datetime, timedelta, timezone

import pytest

import repo
from seed.load import load_posts, parse_dt, shift_posts

NOW = datetime(2026, 12, 11, 0, 0, tzinfo=timezone.utc)
BASE = datetime(2026, 8, 5, 9, 0, tzinfo=timezone.utc)


def make_post(title="글", days_after=0, comments=None):
    return {
        "title": title,
        "body": "b",
        "author": "a",
        "tags": ["RAG"],
        "created_at": (BASE + timedelta(days=days_after)).isoformat(timespec="seconds"),
        "comments": comments or [],
    }


def test_shift_moves_newest_to_now():
    out = shift_posts([make_post("a", 0), make_post("b", 2)], now=NOW)
    newest = max(parse_dt(p["_created_at"]) for p in out)
    assert abs((newest - NOW).total_seconds()) < 1


def test_shift_preserves_gaps():
    out = shift_posts([make_post("a", 0), make_post("b", 2)], now=NOW)
    dates = {p["title"]: parse_dt(p["_created_at"]) for p in out}
    assert dates["b"] - dates["a"] == timedelta(days=2)


def test_shift_keeps_comments_after_post():
    comment = {
        "author": "x",
        "body": "c",
        "created_at": "2026-08-05T12:00:00",
    }
    out = shift_posts([make_post("a", 0, [comment])], now=NOW)[0]
    assert parse_dt(out["comments"][0]["_created_at"]) > parse_dt(out["_created_at"])


def test_shift_handles_naive_datetimes():
    post = make_post("a")
    post["created_at"] = "2026-08-05T09:00:00"  # timezone 없음
    out = shift_posts([post], now=NOW)
    assert out[0]["_created_at"]


def test_shift_reports_bad_date_with_title():
    bad = {"title": "깨진글", "body": "b", "created_at": "not-a-date"}
    with pytest.raises(ValueError) as exc:
        shift_posts([bad], now=NOW)
    assert "깨진글" in str(exc.value)


def test_shift_rejects_implausible_year():
    bad = make_post("미래글")
    bad["created_at"] = "2326-08-18T10:00:00"
    with pytest.raises(ValueError) as exc:
        shift_posts([bad], now=NOW)
    assert "미래글" in str(exc.value)


def test_load_twice_skips_duplicates(db):
    posts = shift_posts([make_post("중복글")], now=NOW)
    assert load_posts(posts, reset=True) == (1, 0)
    assert load_posts(posts, reset=False) == (0, 1)
    assert repo.count_posts() == 1


def test_reset_clears_posts_comments_chunks(db):
    load_posts(shift_posts([make_post("글")], now=NOW), reset=True)
    pid = repo.list_posts()[0]["id"]
    repo.replace_chunks(pid, [{"text": "c", "embedding": None, "model": None}])
    load_posts([], reset=True)
    assert repo.count_posts() == 0
    assert repo.all_chunks() == []


def test_loaded_tags_are_normalized(db):
    post = make_post("태그글")
    post["tags"] = ["RAG", "rag", " RAG "]
    load_posts(shift_posts([post], now=NOW), reset=True)
    assert repo.list_posts()[0]["tags"] == ["rag"]
