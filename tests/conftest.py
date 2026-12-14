import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app as app_module  # noqa: E402
import config  # noqa: E402
import repo  # noqa: E402


@pytest.fixture(autouse=True)
def no_grading_by_default(monkeypatch):
    """기본 테스트는 1콜로 돌리고, AI 태그 생성은 끈다."""
    monkeypatch.setattr(config, "RAG_GRADE", "off")
    monkeypatch.setattr(config, "AUTO_TAG", False)
    monkeypatch.setattr(config, "LOG_PATH", "")
    monkeypatch.setattr(config, "AGENT_LOG_PATH", "")


@pytest.fixture()
def db(tmp_path, monkeypatch):
    """테스트마다 임시 SQLite 파일을 쓰고, 끝나면 사라진다."""
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "test.db"))
    repo.init_db()
    yield


@pytest.fixture()
def client(db):
    app_module.app.config.update(TESTING=True)
    with app_module.app.test_client() as c:
        yield c
