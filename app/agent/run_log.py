"""Agent 실행 이력 저장. 기록 장애는 기존 실행 결과와 구분한다."""
import logging
from datetime import datetime, timezone

from pymongo.errors import PyMongoError

from app.agent.state import ToolStep

logger = logging.getLogger(__name__)


def save(db, result: dict, steps: list[ToolStep]):
    record = {key: result[key] for key in ('run_id', 'request_type', 'termination_reason', 'errors')}
    record.update(steps=steps, created_at=datetime.now(timezone.utc))
    try:
        db.ai_runs.insert_one(record)
    except PyMongoError as error:
        logger.warning('Agent log write failed: run_id=%s error=%s', result['run_id'], type(error).__name__)
