"""Gemini API 연결 확인.

실행: python -m scripts.check_llm
1) 쓸 수 있는 모델 ID 중 flash-lite와 embedding이 들어간 것을 출력한다.
2) .env에 GEMINI_CHAT_MODEL이 있으면 짧은 질문을 보내 답을 출력한다.
"""

import os

from app import llm


def main() -> None:
    print("모델 ID 목록 (flash-lite, embedding):")
    for model in llm.get_client().models.list():
        if "flash-lite" in model.name or "embedding" in model.name:
            print(" ", model.name)

    if not os.environ.get("GEMINI_CHAT_MODEL"):
        print("\n.env의 GEMINI_CHAT_MODEL이 비어 있어서 생성 테스트는 건너뜁니다.")
        return

    print("\n생성 테스트:", llm.generate("한 문장으로 자기소개해 줘."))


if __name__ == "__main__":
    main()
