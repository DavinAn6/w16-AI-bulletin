"""실제 stdio MCP Server와 Gemini API로 Agent를 실행해 결과를 확인한다.

실행: python -m scripts.check_agent              테스트 요청 6개 (PRD §11.5)
      python -m scripts.check_agent --repeat 5   LMS 예시 Draft 점검을 반복해 판단 분포 확인

실제 data/bulletin.db를 읽기만 한다. RAG Index가 없으면 먼저 python -m scripts.build_index를 실행한다.
실행 기록은 콘솔과 logs/agent.log에 남는다.
"""

import argparse
import asyncio
import json
import logging
import sys
from collections import Counter

from app import agent, db

# Gemini 무료 등급은 생성 요청이 분당 15회로 제한된다. duplicate_check 한 번에 생성 호출이
# 약 5회라서 반복 실행 사이에 간격을 둔다.
REPEAT_INTERVAL_SECONDS = 25

# LMS 통합 시나리오의 예시 입력
LMS_DRAFT = (
    "프로세스와 스레드 차이를 공부했는데\n"
    "문맥 교환 비용이 아직 헷갈립니다.\n"
    "이 질문을 게시판에 올려도 될까요?"
)

REQUESTS = [
    ("question", "문맥 교환 비용이 왜 스레드가 더 싸요?"),
    ("duplicate_check", LMS_DRAFT),
    (
        "writing_help",
        "B+ Tree 리프 노드의 연결 구조와 범위 검색 성능이 궁금합니다. 제목과 태그 추천해 줘",
    ),
    ("summarize", "#34 게시글 댓글 흐름 정리해 줘"),
    ("근거 부족", "서울 딸기 농장 비료 종류 알려줘"),
    ("needs_input", "이 글 댓글 요약해 줘"),
]


def show(label: str, data: dict) -> None:
    print(f"\n===== [{label}] type={data['type']} status={data['status']}")
    if data["message"]:
        print("message:", data["message"])
    for tool in data["tools"]:
        target = f"(#{tool['args']['post_id']})" if tool["args"] else ""
        error = f" - {tool['error']}" if tool["error"] else ""
        print(f"  tool {tool['name']}{target} by={tool['by']} {tool['outcome']}{error}")
    if data["result"]:
        print(json.dumps(data["result"], ensure_ascii=False, indent=2))


async def main(repeat: int) -> None:
    conn = db.connect()
    try:
        if repeat:
            counts = Counter()
            for i in range(repeat):
                if i > 0:
                    await asyncio.sleep(REPEAT_INTERVAL_SECONDS)
                data = await agent.run(
                    conn,
                    request_type="duplicate_check",
                    draft={"title": "", "body": LMS_DRAFT},
                )
                result = data["result"] or {}
                key = (
                    data["status"],
                    result.get("assessment"),
                    result.get("recommendation"),
                    result.get("target_post_id"),
                )
                counts[key] += 1
                read = [
                    p["id"]
                    for p in result.get("related_posts", [])
                    if p["read_status"] == "read"
                ]
                print(f"[{i + 1}/{repeat}] {key} read={read}")
            print("\n(status, assessment, recommendation, target) 분포")
            for key, count in counts.most_common():
                print(f"  {count}회 {key}")
        else:
            for label, message in REQUESTS:
                show(label, await agent.run(conn, message=message))
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=0)
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stderr,
        format="%(levelname)s:     %(name)s - %(message)s",
    )
    asyncio.run(main(parser.parse_args().repeat))
