"""
Build the benchmark cases from the request templates
"""
import csv
from dataclasses import dataclass
from pathlib import Path

"""
Constants
"""
ROOT = Path(__file__).resolve().parent.parent.parent
TEMPLATES = ROOT / "data" / "requests" / "templates.csv"

"""
Models
"""
@dataclass
class Template:
    """One request template, w/ placeholders"""

    id: str
    group: str
    request: str
    request_set: str
    tool_calls: list[str]
    batch_sizes: list[int]
    expected: str


"""
Helpers
"""
def read_templates(file: Path) -> list[dict]:
    """Read the templates from the CSV file."""
    with open(file, encoding="utf-8", newline="") as f:
        return [
            Template(
                id=row["id"],
                group=row["group"],
                request=row["request"],
                request_set=row["request-set"],
                tool_calls=row["tool-calls"].split(" > "),
                batch_sizes=[int(n) for n in row["batch-sizes"].split()],
                expected=row["expected"],
            )
            for row in csv.DictReader(f)
        ]

def main() -> None:
    templates = read_templates(TEMPLATES)
    print(len(templates))
    print(templates[0])
    print(templates[4])

if __name__ == "__main__":
    main()