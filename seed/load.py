"""seed/posts.json을 DB에 넣는다.

날짜는 **load 시점에 shift**한다: 가장 최근 글이 now가 되도록 전체를 같은 간격만큼 이동.
그래서 언제 load해도 "이번 주" 데이터가 살아 있다.

사용:
    python seed/load.py              # 새 글만 추가 (제목 중복은 건너뜀)
    python seed/load.py --reset      # 기존 글/댓글/청크 전부 삭제 후 삽입
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import repo  # noqa: E402

MIN_YEAR, MAX_YEAR = 2000, 2100


def parse_dt(value):
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(str(value))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _check_year(dt, label):
    if not (MIN_YEAR <= dt.year <= MAX_YEAR):
        raise ValueError(f"'{label}'의 created_at 연도가 비정상입니다: {dt.year}")


def shift_posts(posts, now=None):
    """가장 최근 글을 now로 맞추고, 전체를 같은 간격만큼 이동한다."""
    if not posts:
        return []

    now = now or datetime.now(timezone.utc)

    parsed = []
    for i, post in enumerate(posts):
        title = (post.get("title") if isinstance(post, dict) else None) or f"{i + 1}번째 항목"
        try:
            dt = parse_dt(post["created_at"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                f"'{title}'의 created_at이 올바르지 않습니다: {post.get('created_at')!r}"
            ) from exc
        _check_year(dt, title)
        parsed.append(dt)

    shift = now - max(parsed)

    out = []
    for post, dt in zip(posts, parsed):
        comments = []
        for c in post.get("comments") or []:
            try:
                cdt = parse_dt(c["created_at"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(
                    f"'{post.get('title')}'의 댓글 created_at이 올바르지 않습니다: "
                    f"{c.get('created_at')!r}"
                ) from exc
            _check_year(cdt, f"{post.get('title')} 댓글")
            comments.append({**c, "_created_at": (cdt + shift).isoformat(timespec="seconds")})

        out.append(
            {
                **post,
                "_created_at": (dt + shift).isoformat(timespec="seconds"),
                "comments": comments,
            }
        )
    return out


def load_posts(posts, reset=False):
    repo.init_db()
    if reset:
        repo.reset_all()

    inserted = skipped = 0
    for post in posts:
        if repo.title_exists(post["title"]):
            skipped += 1
            continue
        repo.insert_seed_post(post)
        inserted += 1
    return inserted, skipped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default="seed/posts.json")
    ap.add_argument("--reset", action="store_true")
    args = ap.parse_args()

    path = Path(args.file)
    if not path.exists():
        raise SystemExit(f"파일이 없습니다: {path} (먼저 seed/generate.py 실행)")

    posts = json.loads(path.read_text(encoding="utf-8"))
    try:
        posts = shift_posts(posts)
    except ValueError as exc:
        raise SystemExit(f"seed 날짜 오류: {exc}")

    if args.reset:
        print("기존 데이터 삭제")

    inserted, skipped = load_posts(posts, reset=args.reset)
    print(f"완료: {inserted}개 추가, {skipped}개 건너뜀 (총 {repo.count_posts()}개)")


if __name__ == "__main__":
    main()
