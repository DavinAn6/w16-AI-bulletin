"""모듈 경계: HTTP·SQL·LLM 클라이언트는 지정된 파일에서만 import한다."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ALLOWED = {
    "flask": {"app.py"},
    "sqlite3": {"repo.py"},
    "openai": {"llm.py"},
}


def imports(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_external_dependencies_stay_at_boundary():
    offenders = []
    for path in ROOT.rglob("*.py"):
        rel = path.relative_to(ROOT)
        if ".venv" in rel.parts or rel.parts[0] == "tests":
            continue
        for module, owners in ALLOWED.items():
            if module in imports(path) and str(rel) not in owners:
                offenders.append(f"{rel}: {module}")
    assert offenders == []
