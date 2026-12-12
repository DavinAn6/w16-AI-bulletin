"""seed 생성 스크립트의 순수 함수 (C)."""

import json
import sys

import pytest

import llm
import seed.generate as generate
from seed.generate import dedupe_by_title, parse_json_array, validate


def test_parse_json_array_with_noise():
    text = '여기 결과입니다:\n[{"title": "t"}]\n이상입니다.'
    assert parse_json_array(text) == [{"title": "t"}]


def test_main_uses_llm_gateway(tmp_path, monkeypatch):
    payload = json.dumps(
        [
            {
                "title": "t",
                "body": "b",
                "tags": ["os"],
                "created_at": "2026-08-05T09:00:00",
            }
        ],
        ensure_ascii=False,
    )
    calls = {}

    def fake_chat(messages, **kwargs):
        calls["kwargs"] = kwargs
        return payload

    # 예전 구현처럼 OpenAI 클라이언트를 직접 만들면 네트워크 대신 바로 실패한다.
    monkeypatch.setattr(
        generate, "OpenAI", lambda **kw: pytest.fail("direct client"), raising=False
    )
    monkeypatch.setattr(llm, "chat", fake_chat)
    monkeypatch.setattr(
        sys,
        "argv",
        ["generate.py", "--count", "1", "--out", str(tmp_path / "posts.json")],
    )

    generate.main()

    saved = json.loads((tmp_path / "posts.json").read_text(encoding="utf-8"))
    assert saved[0]["title"] == "t"
    assert calls["kwargs"]["temperature"] == 0.9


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
