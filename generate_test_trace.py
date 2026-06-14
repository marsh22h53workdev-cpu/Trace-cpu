#!/usr/bin/env python3
"""Generate test trace log text for trace_analysis.py.

The generated log includes:
- normal TRACE_TASK_BEGIN / TRACE_TASK_END sections
- TASK B function start/end events
- TASK A preemption while TASK B is active
- TASK A known and unknown function intervals
- a TRACE_NG section
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List


TRACE_TASK_BEGIN = 0x1
TRACE_TASK_END = 0x2
TRACE_NG = 0x5
TASK_A_FUNCTION = 0x6
TASK_B_FUNCTION = 0x7
PRE_TASK_HOOK = 0x64
POST_TASK_HOOK = 0x65

TASK_A_ID = 0x2
TASK_B_ID = 0x5


@dataclass(frozen=True)
class EventSpec:
    tick_delta: int
    event: int
    trace_id: int
    arg: int


class TraceBuilder:
    def __init__(self, start_ts: int = 0x23F, start_cputime: int = 234) -> None:
        self.ts = start_ts
        self.cputime = start_cputime
        self.pc_time = datetime(2026, 7, 29, 15, 38, 37, 879000, timezone(timedelta(hours=9)))
        self.lines: List[str] = []

    def add(self, tick_delta: int, event: int, trace_id: int, arg: int) -> None:
        self.ts += tick_delta
        self.cputime += tick_delta * 13
        self.pc_time += timedelta(milliseconds=1)
        self.lines.append(
            f"[{format_pc_time(self.pc_time)}] "
            f"{self.cputime} DEBUG@{self.ts:x},{event:x},{trace_id:x},{arg:x}"
        )


def format_pc_time(value: datetime) -> str:
    return value.isoformat(timespec="milliseconds")


def build_test_trace() -> str:
    builder = TraceBuilder()

    section1_body = [
        EventSpec(0x001, TASK_B_FUNCTION, 0x1, 0x0),
        EventSpec(0x120, POST_TASK_HOOK, TASK_B_ID, 0x0),
        EventSpec(0x010, PRE_TASK_HOOK, TASK_A_ID, 0x0),
        EventSpec(0x020, TASK_A_FUNCTION, 0x1, 0x0),
        EventSpec(0x100, TASK_A_FUNCTION, 0x2, 0x0),
        EventSpec(0x040, TASK_A_FUNCTION, 0x3, 0x0),
        EventSpec(0x060, TASK_A_FUNCTION, 0x4, 0x0),
        EventSpec(0x010, POST_TASK_HOOK, TASK_A_ID, 0x0),
        EventSpec(0x010, PRE_TASK_HOOK, TASK_B_ID, 0x0),
        EventSpec(0x080, TASK_B_FUNCTION, 0x1, 0x1),
    ]
    add_section(builder, section1_body, TRACE_TASK_END)

    section2_body = [
        EventSpec(0x020, TASK_B_FUNCTION, 0x2, 0x0),
        EventSpec(0x090, TASK_B_FUNCTION, 0x2, 0x1),
        EventSpec(0x020, TASK_B_FUNCTION, 0x3, 0x0),
        EventSpec(0x070, POST_TASK_HOOK, TASK_B_ID, 0x0),
        EventSpec(0x010, PRE_TASK_HOOK, TASK_A_ID, 0x0),
        EventSpec(0x010, TASK_A_FUNCTION, 0x4, 0x0),
        EventSpec(0x080, TASK_A_FUNCTION, 0x5, 0x0),
        EventSpec(0x090, TASK_A_FUNCTION, 0x6, 0x0),
        EventSpec(0x010, POST_TASK_HOOK, TASK_A_ID, 0x0),
        EventSpec(0x010, PRE_TASK_HOOK, TASK_B_ID, 0x0),
        EventSpec(0x050, TASK_B_FUNCTION, 0x3, 0x1),
    ]
    add_section(builder, section2_body, TRACE_NG)

    return "\n".join(builder.lines) + "\n"


def add_section(builder: TraceBuilder, body: List[EventSpec], end_event: int) -> None:
    start_ts = builder.ts
    builder.add(0, TRACE_TASK_BEGIN, 0x0, 0x0)

    for event in body:
        builder.add(event.tick_delta, event.event, event.trace_id, event.arg)

    end_arg = builder.ts - start_ts
    builder.add(0x001, end_event, 0x0, end_arg + 0x001)


def parse_args(argv: List[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate test trace log text.")
    parser.add_argument(
        "-o",
        "--output",
        help="Output file path. If omitted, the trace log is written to stdout.",
    )
    return parser.parse_args(argv)


def main(argv: List[str]) -> int:
    args = parse_args(argv)
    text = build_test_trace()

    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
