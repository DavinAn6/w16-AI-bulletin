"""Run-level tool call ledger.

같은 tool을 같은 args로 반복하면 비용만 쓰고 진전이 없다.
key는 `(tool, canonical_json(arguments))`이고, 성공/오류 상태에 따라
재실행·skip·finalize를 결정한다.
"""

import hashlib
import json
import re
from dataclasses import dataclass

_WHITESPACE = re.compile(r"\s+")
_CASEFOLD_KEYS = {"query", "keyword", "tag"}


def _canonical_value(value, key=None):
    if isinstance(value, str):
        text = _WHITESPACE.sub(" ", value.strip())
        if key in _CASEFOLD_KEYS:
            text = text.casefold()
        return text
    if isinstance(value, dict):
        return {
            name: _canonical_value(item, name)
            for name, item in sorted(value.items())
        }
    if isinstance(value, list):
        return [_canonical_value(item) for item in value]
    return value


def canonical_args(arguments):
    return json.dumps(
        _canonical_value(arguments or {}),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def _result_hash(result):
    raw = json.dumps(result, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


@dataclass
class LedgerEntry:
    attempts: int = 0
    last_status: str = ""
    last_error: dict | None = None
    result_hash: str | None = None


class CallLedger:
    def __init__(self):
        self.entries = {}
        self.possible_exhaustion = []
        self._result_keys = {}

    def check(self, name, arguments=None):
        entry = self.entries.get((name, canonical_args(arguments)))
        if entry is None:
            return "execute"
        if entry.last_status == "success":
            return "skip_success"
        if entry.attempts <= 1:
            return "execute"
        return "finalize_error"

    def record(self, name, arguments, response):
        key = (name, canonical_args(arguments))
        entry = self.entries.setdefault(key, LedgerEntry())
        entry.attempts += 1

        ok = bool(response and response.get("ok"))
        entry.last_status = "success" if ok else "error"
        entry.last_error = None if ok else (response.get("error") or {})

        if ok:
            result_hash = _result_hash(response.get("result"))
            entry.result_hash = result_hash
            previous = self._result_keys.get(result_hash)
            if previous is not None and previous != key:
                self.possible_exhaustion.append(
                    {
                        "tool": name,
                        "result_hash": result_hash,
                        "previous_tool": previous[0],
                    }
                )
            else:
                self._result_keys[result_hash] = key

        return entry
