#!/usr/bin/env python3
"""Antigravity PreInvocation hook: lightweight anti-silence progress nudge."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

MARKER = "[进度提醒]"
NUDGE_TEXT = (
    "[进度提醒] 你已经连续静默调用工具一段时间了，用户看不到思考和工具细节。"
    "下一回合请随工具调用顺手附带 1 句简短中文进展，说明刚确认什么、下一步做什么，"
    "说完直接调用工具继续，不要只说话不干活。"
)

DEFAULT_OPENING_TURNS = 2
DEFAULT_OPENING_SECONDS = 12
DEFAULT_OPENING_MAX_TURNS = 4
DEFAULT_TURN_THRESHOLD = 5
DEFAULT_SECONDS_THRESHOLD = 60
DEFAULT_MAX_NUDGES = 1
TAIL_READ_BYTES = 262_144


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return max(minimum, int(raw))
    except ValueError:
        return default


def parse_iso_epoch(ts_str: Any) -> float | None:
    if not isinstance(ts_str, str) or not ts_str:
        return None
    try:
        norm = ts_str[:-1] + "+00:00" if ts_str.endswith("Z") else ts_str
        return datetime.fromisoformat(norm).timestamp()
    except ValueError:
        return None


def resolve_transcript_path(payload: dict[str, Any]) -> Path | None:
    tp = payload.get("transcriptPath")
    if isinstance(tp, str) and tp:
        p = Path(tp)
        if p.name == "transcript_full.jsonl":
            compact = p.with_name("transcript.jsonl")
            if compact.is_file():
                return compact
        if p.is_file():
            return p

    cid = payload.get("conversationId")
    if isinstance(cid, str) and cid:
        home = Path.home() / ".gemini"
        for surface in ("antigravity-cli", "antigravity", "antigravity-ide"):
            p = home / surface / "brain" / cid / ".system_generated" / "logs" / "transcript.jsonl"
            if p.is_file():
                return p
    return None


def read_tail_lines(path: Path, max_bytes: int = TAIL_READ_BYTES) -> list[bytes]:
    size = path.stat().st_size
    if size <= 0:
        return []
    with open(path, "rb") as fb:
        seek_pos = max(0, size - max_bytes)
        fb.seek(seek_pos)
        chunk = fb.read()
    lines = chunk.splitlines()
    if seek_pos > 0 and lines:
        lines = lines[1:]
    return lines


def analyze_silence(
    lines: list[bytes],
    now_epoch: float,
    max_nudges: int = DEFAULT_MAX_NUDGES,
) -> tuple[int, float | None, int, bool]:
    """Scan backward to the latest user turn, spoken planner reply, or checkpoint."""
    silent_turns = 0
    nudges_in_stretch = 0
    has_spoken_in_turn = False
    anchor_epoch: float | None = None
    oldest_epoch: float | None = None

    for raw in reversed(lines):
        if not raw.strip():
            continue
        try:
            obj = json.loads(raw.decode("utf-8", "replace"))
        except json.JSONDecodeError:
            continue

        if not isinstance(obj, dict):
            continue
        ts = parse_iso_epoch(obj.get("created_at"))
        if ts is not None:
            oldest_epoch = ts

        stype = obj.get("type")
        if stype in ("USER_INPUT", "CHECKPOINT"):
            if anchor_epoch is None:
                anchor_epoch = ts
            break
        if stype == "SYSTEM_MESSAGE":
            if MARKER in str(obj.get("content") or ""):
                nudges_in_stretch += 1
                if anchor_epoch is None:
                    anchor_epoch = ts
                if nudges_in_stretch >= max_nudges:
                    break
            continue
        if stype == "PLANNER_RESPONSE":
            content = str(obj.get("content") or "").strip()
            if content:
                has_spoken_in_turn = True
                if anchor_epoch is None:
                    anchor_epoch = ts
                break
            if obj.get("tool_calls"):
                silent_turns += 1

    ref_epoch = anchor_epoch if anchor_epoch is not None else oldest_epoch
    silent_seconds = max(0.0, now_epoch - ref_epoch) if ref_epoch is not None else None
    return silent_turns, silent_seconds, nudges_in_stretch, has_spoken_in_turn


def should_nudge(payload: dict[str, Any], now_epoch: float | None = None) -> bool:
    inv_num = payload.get("invocationNum")
    if isinstance(inv_num, int) and inv_num <= 0:
        return False

    if payload.get("parentConversationId"):
        return False
    cid = payload.get("conversationId")
    rcid = payload.get("rootConversationId")
    if isinstance(cid, str) and isinstance(rcid, str) and cid and rcid and rcid != cid:
        return False

    tpath = resolve_transcript_path(payload)
    if tpath is None:
        return False

    # Skip agy subagent sessions (step 0 is a SYSTEM_MESSAGE sent by parent agent)
    with open(tpath, "rb") as fb:
        first_raw = fb.readline()
    if first_raw:
        try:
            first_obj = json.loads(first_raw.decode("utf-8", "replace"))
        except json.JSONDecodeError:
            first_obj = None
        if (
            isinstance(first_obj, dict)
            and first_obj.get("type") == "SYSTEM_MESSAGE"
            and "[Message]" in str(first_obj.get("content") or "")
        ):
            return False

    opening_turns = _env_int("AGY_SILENT_NUDGE_OPENING_TURNS", DEFAULT_OPENING_TURNS)
    opening_seconds = _env_int("AGY_SILENT_NUDGE_OPENING_SECONDS", DEFAULT_OPENING_SECONDS)
    opening_max_turns = _env_int("AGY_SILENT_NUDGE_OPENING_MAX_TURNS", DEFAULT_OPENING_MAX_TURNS)
    turn_threshold = _env_int("AGY_SILENT_NUDGE_TURNS", DEFAULT_TURN_THRESHOLD)
    sec_threshold = _env_int("AGY_SILENT_NUDGE_SECONDS", DEFAULT_SECONDS_THRESHOLD)
    max_nudges = _env_int("AGY_SILENT_NUDGE_MAX", DEFAULT_MAX_NUDGES)

    lines = read_tail_lines(tpath)
    if not lines:
        return False

    now = datetime.now().timestamp() if now_epoch is None else now_epoch
    silent_turns, silent_seconds, nudges_in_stretch, has_spoken_in_turn = analyze_silence(
        lines, now, max_nudges=max_nudges
    )

    if nudges_in_stretch >= max_nudges or silent_turns <= 0:
        return False

    if not has_spoken_in_turn:
        if silent_turns >= opening_max_turns:
            return True
        if (
            silent_turns >= opening_turns
            and silent_seconds is not None
            and silent_seconds >= opening_seconds
        ):
            return True

    if silent_turns >= turn_threshold:
        return True
    return silent_seconds is not None and silent_seconds >= sec_threshold


def main() -> None:
    try:
        raw_in = sys.stdin.buffer.read().decode("utf-8", "replace")
        if not raw_in.strip():
            print("{}")
            return
        payload = json.loads(raw_in)
        if not isinstance(payload, dict) or not should_nudge(payload):
            print("{}")
            return
        print(
            json.dumps(
                {"injectSteps": [{"systemMessage": {"systemMessage": NUDGE_TEXT}}]},
                ensure_ascii=True,
            )
        )
    except (OSError, ValueError, OverflowError):
        print("{}")


if __name__ == "__main__":
    main()
