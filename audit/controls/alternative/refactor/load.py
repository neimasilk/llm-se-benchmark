# load.py
"""Loading logic: writing the HTML report to disk."""

from pathlib import Path
from typing import Dict


def write_html_report(report: Dict[str, int], output_path: str | Path) -> None:
    """Generate a simple HTML report and write it to *output_path*.

    Parameters
    ----------
    report
        Mapping from error message to count.
    output_path
        Path where the generated HTML will be written.
    """
    html = "<html><body><h1>Report</h1><ul>"
    for msg, count in sorted(report.items()):
        html += f"<li>{msg}: {count}</li>"
    html += "</ul></body></html>"
    Path(output_path).write_text(html, encoding="utf-8")
