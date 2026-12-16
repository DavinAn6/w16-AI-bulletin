"""Flask 앱 또는 MCP 서버 한 인스턴스에서 사용하는 공용 의존성."""
from threading import Lock

from app.db import connect_database
from app.llm import AIService


class Services:
    def __init__(self, *, database=None, ai=None):
        self._database = database
        self._ai = ai
        self._client = None
        self._lock = Lock()

    def database(self):
        with self._lock:
            if self._database is None:
                self._client, self._database = connect_database()
            return self._database

    def ai(self):
        with self._lock:
            if self._ai is None:
                self._ai = AIService()
            return self._ai

    def close(self):
        """직접 만든 MongoDB 연결만 닫고 외부에서 주입한 DB는 유지한다."""
        with self._lock:
            if self._client is not None:
                self._client.close()
                self._client = self._database = None
