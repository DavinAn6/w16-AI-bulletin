"""CLI: 인덱싱 재실행.

    python -m rag.index            # 청크 없는 글만
    python -m rag.index --missing  # 위와 같음
    python -m rag.index --all      # 전체 재인덱싱
    python -m rag.index --post <id>
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import repo  # noqa: E402
from rag import indexer  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--all", action="store_true", help="전체 재인덱싱")
    group.add_argument("--missing", action="store_true", help="청크 없는 글만")
    ap.add_argument("--post", default=None, help="특정 글 ID")
    args = ap.parse_args()

    repo.init_db()

    if args.post:
        count = indexer.index_post(args.post)
        print(f"{args.post}: {count} chunks")
        return

    count = indexer.index_all(missing_only=not args.all)
    print(f"indexed chunks: {count}")


if __name__ == "__main__":
    main()
