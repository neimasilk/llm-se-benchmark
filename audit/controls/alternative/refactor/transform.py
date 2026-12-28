# transform.py
"""Transformation logic for log data."""

from collections import defaultdict
from typing import Dict, Iterable, Tuple

# The report data structure: mapping from message to count
Report = Dict[str, int]


def build_error_report(error_entries: Iterable[Tuple[str, str]]) -> Report:
    """Count occurrences of each error message.

    Parameters
    ----------
    error_entries: Iterable[Tuple[date, msg]]
        Each tuple contains the date string and the error message.

    Returns
    -------
    Report
        Mapping from error message to its frequency.
    """
    report: Report = defaultdict(int)
    for _date, msg in error_entries:
        report[msg] += 1
    return dict(report)
