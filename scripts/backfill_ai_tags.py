"""모든 글의 AI 태그를 다시 생성한다.

    .venv/bin/python scripts/backfill_ai_tags.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import repo  # noqa: E402
from autotag import generate  # noqa: E402


def main():
    repo.init_db()
    post_ids = repo.list_post_ids()
    for post_id in post_ids:
        post = repo.get_post(post_id)
        tags = generate(post)
        print(f"{post_id}: {tags}")

    print(f"완료: {len(post_ids)}개")


if __name__ == "__main__":
    main()
