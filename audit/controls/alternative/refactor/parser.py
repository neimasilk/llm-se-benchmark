# parser.py
"""Parsing utilities for log lines using regular expressions."""

import re
from typing import Optional

# Regex patterns for log lines
ERROR_PATTERN = re.compile(r"^(?P<date>\S+ \S+) ERROR (?P<msg>.+)$")
INFO_PATTERN = re.compile(r"^(?P<date>\S+ \S+) INFO (?P<msg>.+)$")
USER_PATTERN = re.compile(r"User\s+(?P<user_id>\d+)")


def parse_error_line(line: str) -> Optional[dict]:
    """Parse a line that contains an ERROR entry.

    Returns a dict with keys ``date`` and ``msg`` or None if the line does not match.
    """
    match = ERROR_PATTERN.match(line)
    if not match:
        return None
    return {
        "date": match.group("date"),
        "msg": match.group("msg").strip(),
    }


def parse_info_line(line: str) -> Optional[dict]:
    """Parse a line that contains an INFO entry.

    If the line contains a user action, returns a dict with ``date``, ``type`` and ``user``.
    Otherwise, returns None.
    """
    match = INFO_PATTERN.match(line)
    if not match:
        return None
    msg = match.group("msg").strip()
    user_match = USER_PATTERN.search(msg)
    if user_match:
        return {
            "date": match.group("date"),
            "type": "USER_ACTION",
            "user": user_match.group("user_id"),
        }
    return None
