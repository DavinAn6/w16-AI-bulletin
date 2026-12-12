"""seed 생성 스크립트의 순수 함수 (C)."""

import pytest

from seed.generate import dedupe_by_title, parse_json_array, strip_fences, validate


def test_strip_fences_json():
    assert strip_fences('```json\n[{"a": 1}]\n```') == '[{"a": 1}]'


def test_strip_fences_plain():
    assert strip_fences('[{"a": 1}]') == '[{"a": 1}]'


def test_parse_json_array_with_noise():
    text = '여기 결과입니다:\n[{"title": "t"}]\n이상입니다.'
    assert parse_json_array(text) == [{"title": "t"}]


def test_parse_json_array_raises_without_array():
    with pytest.raises(ValueError):
        parse_json_array("배열이 없습니다")


def test_parse_json_array_allows_control_characters():
    text = '[{"title": "줄바꿈\n들어간 제목"}]'  # 문자열 안에 실제 개행
    assert parse_json_array(text)[0]["title"] == "줄바꿈\n들어간 제목"


def test_validate_drops_empty_title_or_body():
    items = [
        {"title": "", "body": "b"},
        {"title": "t", "body": "   "},
        {"title": "ok", "body": "b"},
    ]
    out = validate(items)
    assert [x["title"] for x in out] == ["ok"]


def test_validate_caps_tags_and_comments():
    item = {
        "title": "t",
        "body": "b",
        "tags": ["a", "b", "c", "d", "e", "f"],
        "comments": [{"body": str(i)} for i in range(4)],
    }
    out = validate([item])[0]
    assert len(out["tags"]) == 5
    assert len(out["comments"]) == 2


def test_validate_drops_empty_comment_body():
    item = {"title": "t", "body": "b", "comments": [{"body": " "}, {"body": "ok"}]}
    out = validate([item])[0]
    assert [c["body"] for c in out["comments"]] == ["ok"]


def test_validate_fills_missing_comment_date_after_post():
    item = {
        "title": "t",
        "body": "b",
        "created_at": "2026-08-05T09:00:00",
        "comments": [{"body": "날짜 없음"}],
    }
    out = validate([item])[0]
    assert out["comments"][0]["created_at"] > "2026-08-05T09:00:00"


def test_dedupe_by_title():
    items = [{"title": "a"}, {"title": "a"}, {"title": "b"}]
    assert [x["title"] for x in dedupe_by_title(items)] == ["a", "b"]
