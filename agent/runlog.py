"""Agent run log: JSONL persistence + recent memory tail."""

import json
import logging
import os
import threading
from collections import deque
from datetime import datetime, timezone

import config
from tools import audit

logger = logging.getLogger("agent.runlog")
_LOCK = threading.Lock()
_RUNS = deque(maxlen=100)


class StepRecorder:
    """tool 실행 1건을 run 로그 step으로 남긴다. 원문은 저장하지 않는다."""

    def __init__(self):
        self.entries = []

    def record(
        self,
        *,
        step,
        tool,
        arguments,
        response,
        duration_ms,
        model,
        skipped=False,
    ):
        response = response or {}
        ok = bool(response.get("ok"))
        error = response.get("error") or {}
        entry = {
            "step": step,
            "tool": tool,
            "args_summary": audit.redact_arguments(tool, arguments),
            "ok": ok,
            "error": None if ok else error.get("code", "TOOL_FAILED"),
            "duration_ms": round(duration_ms, 1),
            "model": model,
        }
        if skipped:
            entry["skipped"] = True
        self.entries.append(entry)
        return entry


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
    """run 1개를 메모리와 JSONL에 남긴다. 실패해도 Agent 응답은 막지 않는다."""
    entry = {
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **entry,
    }
    _RUNS.append(entry)

    path = config.AGENT_LOG_PATH
    if not path:
        return entry

    line = json.dumps(entry, ensure_ascii=False, default=str) + "\n"
    try:
        with _LOCK:
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)

            if config.AGENT_LOG_MAX_BYTES > 0 and os.path.exists(path):
                size = os.path.getsize(path) + len(line.encode("utf-8"))
                if size > config.AGENT_LOG_MAX_BYTES:
                    _rotate(path, config.AGENT_LOG_BACKUP_COUNT)

            with open(path, "a", encoding="utf-8") as file:
                file.write(line)
    except OSError as exc:
        logger.warning("agent run log write failed: %s", exc)
    return entry


def recent(limit=20, trace_id=None):
    """최근 run을 최신순으로 반환한다."""
    runs = list(_RUNS)
    if trace_id is not None:
        runs = [run for run in runs if run.get("trace_id") == trace_id]
    return runs[::-1][:limit]


def clear():
    _RUNS.clear()
