"""MCP Server를 실제 stdio로 실행해 Tool 목록과 호출을 확인한다.

실행: python -m scripts.check_mcp
MCP Client가 app.mcp_server를 자식 프로세스로 띄우고 stdin/stdout으로 메시지를 주고받는다.
Server 로그(stderr)는 이 터미널에 그대로 보인다.

실제 data/bulletin.db를 읽기만 하고, 검색 Tool 2개가 Embedding API를 1번씩 호출한다.
RAG Index가 없으면 먼저 python -m scripts.build_index를 실행한다.
"""

import asyncio
import json
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

ROOT = Path(__file__).resolve().parent.parent

# LMS 통합 시나리오의 예시 입력. 제목 없이 본문만 있는 Draft다.
DRAFT = {
    "body": "프로세스와 스레드 차이를 공부했는데 문맥 교환 비용이 아직 헷갈립니다.\n"
    "이 질문을 게시판에 올려도 될까요?"
}


def show(label: str, result) -> None:
    print(f"\n[{label}] is_error={result.is_error}")
    if result.is_error:
        print(" ", result.content[0].text)
    else:
        print(json.dumps(result.structured_content, ensure_ascii=False, indent=2))


async def main() -> None:
    # sys.executable: 지금 venv의 Python으로 Server를 띄운다.
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "app.mcp_server"], cwd=str(ROOT)
    )
    async with Client(params) as client:
        print("Protocol 버전:", client.protocol_version)
        tools = (await client.list_tools()).tools
        print("Tool 목록:", [tool.name for tool in tools])

        # 통합 시나리오 3~4단계: 유사 Post 검색 → 1위 후보 상세 조회
        duplicate = await client.call_tool("detect_duplicate", DRAFT)
        show("detect_duplicate", duplicate)
        candidates = duplicate.structured_content["candidates"]
        if candidates:
            post = await client.call_tool("get_post", {"post_id": candidates[0]["id"]})
            print(f"\n[get_post #{candidates[0]['id']}] is_error={post.is_error}")
            content = post.structured_content
            print(f"  {content['title']} | Tag {content['tags']}")
            print(f"  Comment {len(content['comments'])}개")

        show("suggest_tags", await client.call_tool("suggest_tags", DRAFT))

        # 실패 경로: 없는 ID, 검증 실패
        show("get_post 없는 ID", await client.call_tool("get_post", {"post_id": 99999}))
        show(
            "detect_duplicate 빈 본문",
            await client.call_tool("detect_duplicate", {"body": " "}),
        )


if __name__ == "__main__":
    asyncio.run(main())
