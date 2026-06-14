#!/usr/bin/env python3
"""Trace log analyzer.

This script reads a trace log file and writes report.csv and report_summary.csv
to the current working directory. It uses only Python standard libraries.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple


TIME_UNIT_MS = 0.0000125

EVENT_NAMES = {
    1: "TRACE_TASK_BEGIN",
    2: "TRACE_TASK_END",
    5: "TRACE_NG",
    6: "TASK_A_FUNCTION",
    7: "TASK_B_FUNCTION",
    100: "PRE_TASK_HOOK",
    101: "POST_TASK_HOOK",
}

TASK_NAMES = {
    1: "POWER",
    2: "TASK A",
    3: "DISPLAY",
    4: "1MS",
    5: "TASK B",
}

TASK_A_ID = 2
TASK_B_ID = 5

TASK_A_FUNCTIONS = {
    (1, 2): "BswM",
    (2, 3): "EcuM",
    (4, 5): "Fee",
    (5, 6): "vMemAc",
}

TASK_B_FUNCTIONS = {
    1: "SOUND",
    2: "SW_INPUT",
    3: "SYSTEM",
    4: "PORT",
}

LOG_PATTERN = re.compile(
    r"^\[(?P<pc_time>[^\]]+)\]\s+"
    r"(?P<cputime>\S+)\s+"
    r"(?P<level>[^@\s]+)@"
    r"(?P<ts>[0-9A-Fa-f]+),"
    r"(?P<event>[0-9A-Fa-f]+),"
    r"(?P<id>[0-9A-Fa-f]+),"
    r"(?P<arg>[0-9A-Fa-f]+)\s*$"
)


@dataclass(frozen=True)
class TraceEvent:
    line_number: int
    pc_time: str
    cputime: str
    level: str
    ts_raw: str
    ts: int
    event_raw: str
    event_id: int
    trace_id_raw: str
    trace_id: int
    arg_raw: str
    arg: int
    section_index: int


@dataclass
class SummaryItem:
    item_type: str
    item_name: str
    count: int = 0
    total_ms: float = 0.0


class Analyzer:
    def __init__(self) -> None:
        self.section_index = 0
        self.current_task: Optional[int] = TASK_B_ID
        self.task_a_last_id: Optional[int] = None
        self.task_b_active: Dict[int, bool] = {}
        self.summary: Dict[Tuple[int, str, str], SummaryItem] = {}

    def parse_lines(self, lines: Iterable[str]) -> List[TraceEvent]:
        events: List[TraceEvent] = []
        for line_number, line in enumerate(lines, start=1):
            stripped = line.strip()
            if not stripped:
                continue

            match = LOG_PATTERN.match(stripped)
            if not match:
                raise ValueError(f"line {line_number}: invalid log format: {stripped}")

            event_id = int(match.group("event"), 16)
            if event_id == 1:
                self.section_index += 1
                self.current_task = TASK_B_ID
                self.task_a_last_id = None
                self.task_b_active.clear()

            events.append(
                TraceEvent(
                    line_number=line_number,
                    pc_time=match.group("pc_time"),
                    cputime=match.group("cputime"),
                    level=match.group("level"),
                    ts_raw=match.group("ts"),
                    ts=int(match.group("ts"), 16),
                    event_raw=match.group("event"),
                    event_id=event_id,
                    trace_id_raw=match.group("id"),
                    trace_id=int(match.group("id"), 16),
                    arg_raw=match.group("arg"),
                    arg=int(match.group("arg"), 16),
                    section_index=self.section_index,
                )
            )
        return events

    def analyze(self, events: List[TraceEvent]) -> None:
        previous: Optional[TraceEvent] = None
        for event in events:
            if previous is not None and event.section_index == previous.section_index:
                diff_ms = ticks_to_ms(event.ts - previous.ts)
                if diff_ms > 0:
                    self._add_elapsed_time(previous.section_index, diff_ms, event)

            self._apply_event(event)
            previous = event

    def _add_elapsed_time(self, section_index: int, diff_ms: float, next_event: TraceEvent) -> None:
        active_item = self._active_item(next_event)
        if active_item is None:
            return

        key = (section_index, active_item[0], active_item[1])
        if key not in self.summary:
            self.summary[key] = SummaryItem(*active_item)
        self.summary[key].total_ms += diff_ms
        if active_item[0] in ("TASK_A_FUNCTION", "TASK_A_OTHER"):
            self.summary[key].count += 1

    def _active_item(self, next_event: TraceEvent) -> Optional[Tuple[str, str]]:
        if self.current_task == TASK_A_ID:
            if self.task_a_last_id is not None and next_event.event_id == 6:
                function_name = TASK_A_FUNCTIONS.get((self.task_a_last_id, next_event.trace_id))
                if function_name:
                    return ("TASK_A_FUNCTION", function_name)
            return ("TASK_A_OTHER", "TASK_A_OTHER")

        if self.current_task == TASK_B_ID:
            active_ids = [trace_id for trace_id, active in self.task_b_active.items() if active]
            if not active_ids:
                return None
            trace_id = active_ids[-1]
            return ("TASK_B_FUNCTION", TASK_B_FUNCTIONS.get(trace_id, f"UNKNOWN_{trace_id}"))

        return None

    def _apply_event(self, event: TraceEvent) -> None:
        if event.event_id in (1, 2, 5):
            if event.event_id == 1:
                self.current_task = TASK_B_ID
                self.task_a_last_id = None
                self.task_b_active.clear()
            return

        if event.event_id == 6:
            self._apply_task_a_event(event)
            return

        if event.event_id == 7:
            self._apply_task_b_event(event)
            return

        if event.event_id == 100:
            self.current_task = event.trace_id
            return

        if event.event_id == 101:
            if self.current_task == event.trace_id:
                self.current_task = None
            return

    def _apply_task_a_event(self, event: TraceEvent) -> None:
        if self.current_task != TASK_A_ID:
            self.current_task = TASK_A_ID

        self.task_a_last_id = event.trace_id

    def _apply_task_b_event(self, event: TraceEvent) -> None:
        function_name = TASK_B_FUNCTIONS.get(event.trace_id, f"UNKNOWN_{event.trace_id}")
        key = (event.section_index, "TASK_B_FUNCTION", function_name)
        if key not in self.summary:
            self.summary[key] = SummaryItem("TASK_B_FUNCTION", function_name)

        if event.arg == 0:
            self.task_b_active[event.trace_id] = True
            self.summary[key].count += 1
        elif event.arg == 1:
            self.task_b_active[event.trace_id] = False


def ticks_to_ms(ticks: int) -> float:
    return ticks * TIME_UNIT_MS


def event_id_name(event_id: int) -> str:
    return EVENT_NAMES.get(event_id, f"UNKNOWN_{event_id}")


def id_name(event: TraceEvent) -> str:
    if event.event_id in (100, 101):
        return TASK_NAMES.get(event.trace_id, f"UNKNOWN_{event.trace_id}")
    if event.event_id == 7:
        return TASK_B_FUNCTIONS.get(event.trace_id, f"UNKNOWN_{event.trace_id}")
    return ""


def write_report(events: List[TraceEvent], output_path: Path) -> None:
    with output_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                "section_index",
                "lnum",
                "ts",
                "time",
                "event_raw",
                "event_id",
                "event_name",
                "id",
                "id_name",
                "arg",
                "diff_value",
            ]
        )

        previous: Optional[TraceEvent] = None
        for event in events:
            diff_ms = 0.0
            if previous is not None and event.section_index == previous.section_index:
                diff_ms = ticks_to_ms(event.ts - previous.ts)

            writer.writerow(
                [
                    event.section_index,
                    event.line_number,
                    event.ts_raw,
                    f"{ticks_to_ms(event.ts):.6f}",
                    event.event_raw,
                    event.event_id,
                    event_id_name(event.event_id),
                    event.trace_id_raw,
                    id_name(event),
                    event.arg_raw,
                    f"{diff_ms:.6f}",
                ]
            )
            previous = event


def write_summary(
    summary: Dict[Tuple[int, str, str], SummaryItem],
    section_totals: Dict[int, float],
    output_path: Path,
) -> None:
    with output_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                "section_index",
                "item_type",
                "item_name",
                "count",
                "total_ms",
                "average_ms",
                "ratio_percent",
            ]
        )

        for section_index, item_type, item_name in sorted(summary):
            item = summary[(section_index, item_type, item_name)]
            average_ms = item.total_ms / item.count if item.count else 0.0
            total = section_totals.get(section_index, 0.0)
            ratio_percent = item.total_ms / total * 100 if total else 0.0
            writer.writerow(
                [
                    section_index,
                    item.item_type,
                    item.item_name,
                    item.count,
                    f"{item.total_ms:.6f}",
                    f"{average_ms:.6f}",
                    f"{ratio_percent:.2f}",
                ]
            )


def section_totals(events: List[TraceEvent]) -> Dict[int, float]:
    start_ts: Dict[int, int] = {}
    totals: Dict[int, float] = {}
    for event in events:
        if event.event_id == 1:
            start_ts[event.section_index] = event.ts
        elif event.event_id in (2, 5) and event.section_index in start_ts:
            totals[event.section_index] = ticks_to_ms(event.ts - start_ts[event.section_index])
    return totals


def parse_args(argv: List[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyze trace log and output CSV reports.")
    parser.add_argument("input_file", help="Path to input trace log text file.")
    return parser.parse_args(argv)


def main(argv: List[str]) -> int:
    args = parse_args(argv)
    input_path = Path(args.input_file)
    if not input_path.is_file():
        print(f"input file not found: {input_path}", file=sys.stderr)
        return 1

    analyzer = Analyzer()
    try:
        with input_path.open("r", encoding="utf-8") as file:
            events = analyzer.parse_lines(file)
        analyzer.analyze(events)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1

    write_report(events, Path("report.csv"))
    write_summary(analyzer.summary, section_totals(events), Path("report_summary.csv"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
