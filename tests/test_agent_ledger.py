"""Run-level tool call ledger."""

from agent.ledger import CallLedger, canonical_args


def test_canonical_args_sorts_keys_and_collapses_whitespace():
    assert canonical_args({"b": "  x   y ", "a": 1}) == '{"a":1,"b":"x y"}'


def test_canonical_args_casefolds_search_keys_only():
    assert canonical_args({"query": " RAG  Search "}) == '{"query":"rag search"}'
    assert canonical_args({"keyword": " RAG "}) == '{"keyword":"rag"}'
    assert canonical_args({"tag": " RAG "}) == '{"tag":"rag"}'
    assert canonical_args({"title": " RAG  Search "}) == '{"title":"RAG Search"}'


def test_canonical_args_keeps_array_order():
    assert canonical_args({"tags": ["B", "a"]}) != canonical_args(
        {"tags": ["a", "B"]}
    )


def test_success_is_not_executed_again():
    ledger = CallLedger()
    response = {"ok": True, "tool": "search_posts", "result": {"count": 1}}

    assert ledger.check("search_posts", {"query": "RAG"}) == "execute"
    ledger.record("search_posts", {"query": "RAG"}, response)

    assert ledger.check("search_posts", {"query": " rag "}) == "skip_success"


def test_different_arguments_are_allowed():
    ledger = CallLedger()
    ledger.record(
        "search_posts",
        {"query": "RAG"},
        {"ok": True, "tool": "search_posts", "result": {"count": 1}},
    )

    assert ledger.check("search_posts", {"query": "embedding"}) == "execute"


def test_error_allows_one_retry_then_finalizes():
    ledger = CallLedger()
    error = {
        "ok": False,
        "tool": "get_post",
        "error": {"code": "POST_NOT_FOUND", "message": "없음"},
    }
    args = {"post_id": "missing"}

    assert ledger.check("get_post", args) == "execute"
    ledger.record("get_post", args, error)
    assert ledger.check("get_post", args) == "execute"

    ledger.record("get_post", args, error)
    assert ledger.check("get_post", args) == "finalize_error"


def test_same_result_from_different_keys_is_a_log_signal_only():
    ledger = CallLedger()
    result = {"results": [{"post_id": "p1"}]}

    ledger.record(
        "search_posts",
        {"query": "RAG"},
        {"ok": True, "tool": "search_posts", "result": result},
    )
    ledger.record(
        "search_posts",
        {"query": "embedding"},
        {"ok": True, "tool": "search_posts", "result": result},
    )

    assert len(ledger.possible_exhaustion) == 1
    assert ledger.check("search_posts", {"query": "RAG"}) == "skip_success"
    assert ledger.check("search_posts", {"query": "chunk"}) == "execute"
