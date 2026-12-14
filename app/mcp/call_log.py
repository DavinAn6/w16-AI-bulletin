import json
import logging
from datetime import datetime

logger = logging.getLogger('board.mcp')


def log_call(name, validated, result, elapsed):
    record = {
        'tool': name,
        'arguments': validated,
        'ok': result['ok'],
        'error_code': result.get('error', {}).get('code'),
        'duration_ms': round(elapsed * 1000, 2),
    }
    logger.info(json.dumps(record, default=datetime.isoformat))
