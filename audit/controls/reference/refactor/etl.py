"""Reference refactor: ETL phases, regex parsing, separate configuration."""
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

LINE = re.compile(r"^(\S+ \S+) (ERROR|INFO) (.+)$")


@dataclass(frozen=True)
class Config:
    log_file: str = "server.log"
    report_file: str = "report.html"


def extract(cfg: Config) -> list[str]:
    return Path(cfg.log_file).read_text().splitlines()


def transform(lines: list[str]) -> Counter:
    matches = (LINE.match(line) for line in lines)
    return Counter(m[3].strip() for m in matches if m and m[2] == "ERROR")


def load(cfg: Config, counts: Counter) -> None:
    items = "".join(f"<li>{k}: {v}</li>" for k, v in counts.items())
    Path(cfg.report_file).write_text(
        f"<html><body><h1>Report</h1><ul>{items}</ul></body></html>"
    )


if __name__ == "__main__":
    config = Config()
    load(config, transform(extract(config)))
