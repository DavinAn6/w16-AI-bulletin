"""문서 검사 도구 (링크 + 함수 카탈로그)."""

from scripts import check_docs


def test_catalog_entries_keep_module_prefix():
    text = "\n".join(
        [
            "| `app.index()` | — | — |",
            "| `index.main()` | — | — |",
            "| `repo.get_post(post_id)` | ID | 글 |",
            "본문의 `repo.get_post`는 표가 아니다",
        ]
    )
    assert check_docs.catalog_entries(text) == {
        ("app", "index"),
        ("index", "main"),
        ("repo", "get_post"),
    }


def test_compare_distinguishes_same_name_in_different_modules():
    defined = {"app.main", "index.main"}
    documented = {("app", "main"), ("index", "main")}
    assert check_docs.compare(defined, documented) == ([], [])


def test_compare_reports_missing_and_extra():
    defined = {"repo.get_post", "repo.list_posts"}
    documented = {("repo", "get_post"), ("repo", "add_comment")}
    assert check_docs.compare(defined, documented) == (
        ["repo.list_posts"],
        ["repo.add_comment"],
    )


def test_repository_docs_are_consistent():
    assert check_docs.check() == []
