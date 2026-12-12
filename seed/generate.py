"""LLM으로 seed 게시글을 배치 생성한다.

결과는 seed/posts.json에 저장하고, **사람이 검수한 뒤** seed/load.py로 넣는다.
한 번에 30개를 요청하면 잘리므로 배치로 나눈다.

사용:
    python seed/generate.py --count 30 --batch 5
    python seed/generate.py --count 30 --out seed/posts.json --model qwen3:8b
"""

import argparse
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

from openai import OpenAI

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
from tags import normalize_tags  # noqa: E402

TOPICS = [
    "RAG와 임베딩 (chunk size, overlap, 유사도)",
    "알고리즘 스터디 (DP, 그래프, 시간복잡도)",
    "운영체제 (프로세스/스레드, 문맥 교환, 메모리)",
    "네트워크 (TCP, HTTP, 프록시, DNS)",
    "프로젝트 회고 (협업, 일정, 트러블슈팅)",
    "개발 습관 (테스트, 디버깅, 코드리뷰)",
]

PROMPT = """정글(개발 부트캠프) 학습 게시판의 seed 게시글 {n}개를 만들어줘.

주제: {topic}

조건:
- 서로 다른 질문/회고여야 한다. 제목이 겹치면 안 된다.
- 작성자는 student01 ~ student12 중에서 무작위.
- body는 400~900자. 구체적인 상황, 시도한 것, 수치, 고민이 드러나게.
- {n}개 중 1개는 1,200자 이상으로 길게 써줘 (정리글/튜토리얼처럼).
- tags는 2~4개, 소문자로.
- 댓글은 0~2개. 있으면 서로 다른 작성자. 가끔 서로 반대 의견이 갈리는 댓글을 넣어줘.
- created_at은 2026-08-01 ~ 2026-08-20 사이 ISO 8601 (예: "2026-08-05T09:30:00").
- 댓글의 created_at은 게시글보다 뒤.

출력은 **JSON 배열만**. 설명, 인사, 마크다운 코드펜스 금지.
스키마:
[
  {{"title": "...", "body": "...", "author": "student01",
   "tags": ["...", "..."], "created_at": "2026-08-05T09:30:00",
   "comments": [{{"author": "student02", "body": "...", "created_at": "2026-08-05T10:00:00"}}]}}
]
"""


def strip_fences(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def parse_json_array(text):
    text = strip_fences(text)
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1:
        raise ValueError("JSON 배열을 찾지 못했습니다")
    return json.loads(text[start : end + 1], strict=False)


def _one_hour_after(value):
    try:
        dt = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return value
    return (dt + timedelta(hours=1)).isoformat(timespec="seconds")


def validate(items):
    ok = []
    for it in items:
        if not isinstance(it, dict):
            continue
        title = (it.get("title") or "").strip()
        body = (it.get("body") or "").strip()
        if not title or not body:
            continue

        created_at = it.get("created_at") or "2026-08-05T09:00:00"
        comments = []
        for c in it.get("comments") or []:
            if len(comments) >= 2:
                break
            if not isinstance(c, dict):
                continue
            cbody = (c.get("body") or "").strip()
            if not cbody:
                continue
            comments.append(
                {
                    "author": c.get("author") or "student02",
                    "body": cbody,
                    "created_at": c.get("created_at") or _one_hour_after(created_at),
                }
            )

        ok.append(
            {
                "title": title,
                "body": body,
                "author": it.get("author") or "student01",
                "tags": normalize_tags(it.get("tags")),
                "created_at": created_at,
                "comments": comments,
            }
        )
    return ok


def dedupe_by_title(items):
    seen, out = set(), []
    for it in items:
        title = (it.get("title") or "").strip()
        if not title or title in seen:
            continue
        seen.add(title)
        out.append(it)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=30)
    ap.add_argument("--batch", type=int, default=5)
    ap.add_argument("--out", default="seed/posts.json")
    ap.add_argument("--model", default=config.LLM_MODEL)
    args = ap.parse_args()

    client = OpenAI(api_key=config.LLM_API_KEY, base_url=config.LLM_BASE_URL)

    collected = []
    attempt = 0
    while len(collected) < args.count:
        topic = TOPICS[attempt % len(TOPICS)]
        need = min(args.batch, args.count - len(collected))
        attempt += 1
        print(f"[{len(collected)}/{args.count}] {topic} · {need}개 요청 (model={args.model})")

        resp = client.chat.completions.create(
            model=args.model,
            temperature=0.9,
            messages=[
                {"role": "system", "content": "너는 게시판 seed 데이터 생성기다. JSON만 출력한다."},
                {"role": "user", "content": PROMPT.format(n=need, topic=topic) + "\n/no_think"},
            ],
        )
        try:
            items = validate(parse_json_array(resp.choices[0].message.content))
        except (ValueError, json.JSONDecodeError) as exc:
            print(f"  파싱 실패: {exc} (건너뜀)")
            if attempt > args.count * 2:
                raise SystemExit("너무 많이 실패했습니다. 프롬프트를 확인하세요.")
            continue

        collected = dedupe_by_title(collected + items)[: args.count]

        if attempt > args.count * 2:
            raise SystemExit("충분한 글을 만들지 못했습니다. --batch를 줄이거나 모델을 바꿔보세요.")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(collected, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장: {out} ({len(collected)}개)")
    print("다음: 내용을 검수하고 `python seed/load.py` 실행")


if __name__ == "__main__":
    main()
