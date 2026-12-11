import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    # 테스트마다 빈 임시 DB를 쓴다. 실제 data/bulletin.db는 건드리지 않는다.
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    # with 블록에 들어갈 때 lifespan이 실행되어 테이블이 만들어진다.
    with TestClient(app) as test_client:
        yield test_client
