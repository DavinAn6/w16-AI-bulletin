"""Agent eval: tool 선택·근거·거절을 실제 모델로 확인한다.

    .venv/bin/python scripts/eval_agent.py

모델 비결정성 때문에 1회 통과가 보장은 아니다. 실패 케이스는 trace_id와
tools_used/status를 보고 원인을 분리한다.
"""

import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app  # noqa: E402

CASES = Path("eval/agent_questions.json")


def _check(case, result):
    checks = {}
    expected_tools = case.get("expected_tools")
    if expected_tools is not None:
        checks["tools"] = set(expected_tools) <= set(result["tools_used"])

    if case.get("status") is not None:
        checks["status"] = result["status"] == case["status"]

    if case.get("sources") is True:
        checks["sources"] = bool(result["result"]["sources"])
    elif case.get("sources") is False:
        checks["sources"] = not result["result"]["sources"]

    if case.get("evidence") is True:
        payload = result["result"]
        checks["evidence"] = bool(
            payload.get("needs_choice") or payload.get("sources")
        )

    return checks


def classify_failures(checks=None, *, error=False):
    if error:
        return ["exception"]
    checks = checks or {}
    failures = []
    if checks.get("tools") is False:
        failures.append("tool_selection")
    if checks.get("status") is False:
        failures.append("status_mismatch")
    if checks.get("sources") is False:
        failures.append("missing_sources")
    if checks.get("evidence") is False:
        failures.append("missing_evidence")
    return failures


def main():
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    rows = []

    for case in cases:
        started = time.perf_counter()
        payload = {"intent": case.get("intent", "auto"), "question": case["question"]}
        try:
            result = app.run_agent(payload)
        except Exception as exc:  # noqa: BLE001
            print(f"[error] {case['question']}: {exc}")
            rows.append(
                {
                    "case": case,
                    "ok": False,
                    "error": True,
                    "failures": ["exception"],
                    "elapsed": time.perf_counter() - started,
                }
            )
            continue

        checks = _check(case, result)
        failures = classify_failures(checks)
        ok = not failures
        payload_result = result["result"]
        rows.append(
            {
                "case": case,
                "ok": ok,
                "checks": checks,
                "failures": failures,
                "status": result["status"],
                "tools": result["tools_used"],
                "sources": len(payload_result.get("sources") or []),
                "needs_choice": bool(payload_result.get("needs_choice")),
                "trace_id": result["trace_id"],
                "elapsed": time.perf_counter() - started,
            }
        )

        mark = "OK" if ok else "FAIL"
        print(
            f"[{mark}] {case['question']} "
            f"| status={result['status']} tools={result['tools_used']} "
            f"| sources={len(payload_result.get('sources') or [])} "
            f"| needs_choice={bool(payload_result.get('needs_choice'))} "
            f"| {time.perf_counter() - started:.1f}s"
        )
        if not ok:
            print(
                f"  failures={failures} checks={checks} trace={result['trace_id']}"
            )

    failed = [row for row in rows if not row.get("ok")]
    failure_counts = Counter()
    for row in rows:
        for failure in row.get("failures") or []:
            failure_counts[failure] += 1
    elapsed = sum(row.get("elapsed", 0.0) for row in rows)
    print()
    print(f"cases: {len(rows)} | pass: {len(rows) - len(failed)} | fail: {len(failed)}")
    if failure_counts:
        print("실패 유형:")
        for name, count in failure_counts.most_common():
            print(f"  - {name}: {count}")
    print(f"total: {elapsed:.1f}s")
    if failed:
        print("실패 trace_id:")
        for row in failed:
            if row.get("trace_id"):
                print(f"  - {row['trace_id']}")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
