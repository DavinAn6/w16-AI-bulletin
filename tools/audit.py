"""Tool 호출 로그: 민감정보 redaction + JSONL rotation."""

import hashlib
import json
import logging
import os
import threading

import config

logger = logging.getLogger("tools.audit")
_LOCK = threading.Lock()
_SAFE_KEYS = {"post_id", "scope", "days", "limit", "include_ai_tags", "tag"}


def _hash(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def redact_arguments(name, arguments):
    """원문 대신 길이·해시만 남긴다. 짧은 식별자는 그대로 둔다."""
    if not isinstance(arguments, dict):
        return {"type": type(arguments).__name__}

    redacted = {}
    for key, value in arguments.items():
        if isinstance(value, str):
            if key in _SAFE_KEYS:
                redacted[key] = value
            else:
                redacted[f"{key}_len"] = len(value)
                redacted[f"{key}_hash"] = _hash(value)
                if config.LOG_VERBOSE:
                    redacted[f"{key}_preview"] = value[:30]
        elif isinstance(value, (int, float, bool)) or value is None:
            redacted[key] = value
        else:
            redacted[f"{key}_type"] = type(value).__name__
    return redacted


def result_summary(response):
    """결과 본문 대신 키와 개수만 남긴다."""
    if not response or not response.get("ok"):
        return {}

    result = response.get("result")
    if isinstance(result, dict):
        summary = {"result_keys": sorted(result.keys())}
        if isinstance(result.get("count"), int):
            summary["result_count"] = result["count"]
        return summary
    return {"result_type": type(result).__name__}


def _rotate(path, backups):
    if backups <= 0:
        os.remove(path)
        return

    for index in range(backups - 1, 0, -1):
        source = f"{path}.{index}"
        target = f"{path}.{index + 1}"
        if os.path.exists(source):
            os.replace(source, target)
    os.replace(path, f"{path}.1")


def write(entry):
    """JSONL 한 줄을 append한다. 크기를 넘으면 rotation한다."""
    path = config.LOG_PATH
    if not path:
        return

    line = json.dumps(entry, ensure_ascii=False, default=str) + "\n"
    try:
        with _LOCK:
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)

            if config.LOG_MAX_BYTES > 0 and os.path.exists(path):
                size = os.path.getsize(path) + len(line.encode("utf-8"))
                if size > config.LOG_MAX_BYTES:
                    _rotate(path, config.LOG_BACKUP_COUNT)

            with open(path, "a", encoding="utf-8") as file:
                file.write(line)
    except OSError as exc:
        logger.warning("tool call log write failed: %s", exc)
