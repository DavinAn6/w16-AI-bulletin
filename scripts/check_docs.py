"""문서 링크와 함수 카탈로그를 검사한다.

    .venv/bin/python scripts/check_docs.py

함수는 `모듈.이름`으로 비교한다. 같은 이름이 여러 파일에 있어도 구분된다.
"""

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MODULES = {
    "app": "app.py",
    "repo": "repo.py",
    "llm": "llm.py",
    "tags": "tags.py",
    "document": "rag/document.py",
    "chunker": "rag/chunker.py",
    "chunkers": "rag/chunkers.py",
    "text": "rag/text.py",
    "grade": "rag/grade.py",
    "answer": "rag/answer.py",
    "summary": "rag/summary.py",
    "packaging": "rag/packaging.py",
    "indexer": "rag/indexer.py",
    "retriever": "rag/retriever.py",
    "eval": "rag/eval.py",
    "duplicate_eval": "rag/duplicate_eval.py",
    "tag_eval": "rag/tag_eval.py",
    "index": "rag/index.py",
    "generate": "seed/generate.py",
    "load": "seed/load.py",
    "registry": "tools/registry.py",
    "handlers": "tools/handlers.py",
    "errors": "tools/errors.py",
    "definitions": "tools/definitions.py",
    "mcp": "tools/mcp.py",
    "audit": "tools/audit.py",
    "context": "agent/context.py",
    "evidence": "agent/evidence.py",
    "ledger": "agent/ledger.py",
    "runlog": "agent/runlog.py",
    "workflows": "agent/workflows.py",
    "autotag": "autotag.py",
    "backfill_ai_tags": "scripts/backfill_ai_tags.py",
    "eval_retrieval": "scripts/eval_retrieval.py",
    "eval_duplicate": "scripts/eval_duplicate.py",
    "answer_eval": "rag/answer_eval.py",
    "eval_answer": "scripts/eval_answer.py",
    "eval_agent": "scripts/eval_agent.py",
    "eval_tag": "scripts/eval_tag.py",
    "eval_chunking": "scripts/eval_chunking.py",
    "check_docs": "scripts/check_docs.py",
}

CATALOG = "docs/function_flow.md"
LINK_DOCS = ("README.md", "GLOSSARY.md")
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
ROW_RE = re.compile(r"^\| `([A-Za-z_]\w*)\.([A-Za-z_]\w*)\(")


def defined_functions():
    """{모듈.함수: "파일:줄"} — 모듈 최상위 함수만."""
    out = {}
    for module, rel in MODULES.items():
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                out[f"{module}.{node.name}"] = f"{rel}:{node.lineno}"
    return out


def catalog_entries(text):
    """카탈로그 표의 `모듈.함수(` 행 → {(모듈, 함수)}."""
    return {
        (match.group(1), match.group(2))
        for line in text.splitlines()
        if (match := ROW_RE.match(line))
    }


def compare(defined, documented):
    """(문서에 없는 함수, 코드에 없는 함수)를 정렬해 반환한다."""
    documented_keys = {f"{module}.{name}" for module, name in documented}
    return (
        sorted(set(defined) - documented_keys),
        sorted(documented_keys - set(defined)),
    )


def link_problems():
    """README·GLOSSARY·docs의 상대 링크가 실제 파일을 가리키는지 확인한다."""
    files = [ROOT / name for name in LINK_DOCS]
    files.extend(sorted((ROOT / "docs").rglob("*.md")))
    problems = []
    for md in files:
        for target in LINK_RE.findall(md.read_text(encoding="utf-8")):
            path = target.split("#", 1)[0]
            if not path or path.startswith(("http://", "https://", "mailto:")):
                continue
            if not (md.parent / path).resolve().exists():
                problems.append(f"{md.relative_to(ROOT)}: {target}")
    return problems


def check():
    """문제 목록. 비어 있으면 통과."""
    missing, extra = compare(
        defined_functions(),
        catalog_entries((ROOT / CATALOG).read_text(encoding="utf-8")),
    )
    problems = [f"카탈로그 누락: {key}" for key in missing]
    problems += [f"카탈로그 초과: {key}" for key in extra]
    problems += [f"깨진 링크: {item}" for item in link_problems()]
    return problems


def main():
    problems = check()
    if problems:
        for problem in problems:
            print(problem)
        sys.exit(1)
    print(f"문서 링크 OK · 함수 카탈로그 {len(defined_functions())}개 OK")


if __name__ == "__main__":
    main()
