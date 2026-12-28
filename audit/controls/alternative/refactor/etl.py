# etl.py
"""Main entry point for the ETL pipeline.

The script is intentionally simple: it extracts log data, transforms it into a report
structure, and finally loads an HTML representation to disk. All configuration
values live in :mod:`config`.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import List, Tuple

import config
from parser import parse_error_line, parse_info_line
from transform import build_error_report
from load import write_html_report


def extract_log_entries() -> List[Tuple[str, str]]:
    """Read the log file and yield error entries.

    The function returns a list of tuples ``(date, msg)`` for every line that
    contains an ERROR. INFO lines are parsed only to demonstrate the user action
    extraction logic but are ignored for the final report.
    """
    entries: List[Tuple[str, str]] = []
    log_path = Path(config.LOG_FILE)
    if not log_path.exists():
        return entries
    for line in log_path.read_text(encoding="utf-8").splitlines():
        error = parse_error_line(line)
        if error:
            entries.append((error["date"], error["msg"]))
        # Parsing INFO lines demonstrates the user action extraction but
        # does not affect the report.
        parse_info_line(line)
    return entries


def run_pipeline() -> None:
    """Orchestrate the ETL steps."""
    print(f"Connecting to {config.DB_HOST} as {config.DB_USER}...")
    errors = extract_log_entries()
    report = build_error_report(errors)
    write_html_report(report, config.REPORT_FILE)
    print("Done.")


if __name__ == "__main__":
    # For the demo, create a minimal log file if missing.
    if not Path(config.LOG_FILE).exists():
        Path(config.LOG_FILE).write_text(
            "2023-10-01 10:00:00 INFO User 123 logged in\n"
            "2023-10-01 10:05:00 ERROR Connection failed\n"
            "2023-10-01 10:10:00 ERROR Connection failed\n",
            encoding="utf-8",
        )
    run_pipeline()
