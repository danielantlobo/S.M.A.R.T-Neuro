"""
This python script prints a summary of the PACS that have been built
"""

import json
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
GROUND_TRUTH_ROOT = REPO_ROOT / "evaluation" / "ground-truth"

def load(name: str) -> dict | None:
    """
    Returns the ground truth of a PACS, or None if it hasn't been built
    """
    file = GROUND_TRUTH_ROOT / f"{name}.json"
    if not file.is_file():
        print(f"{name}: not built")
        return None

    truth = json.loads(file.read_text())
    print(f"{name}: {len(truth['patients'])} patients, {len(truth['studies'])} studies, "
          f"{len(truth['series'])} series")
    return truth

def main() -> None:
    clean = load("clean-pacs")
    conditioned = load("conditioned-pacs")

    if conditioned is not None:
        print("\nConditions:")
        for name, n in Counter(c["condition"] for c in conditioned["conditions"]).items():
            print(f"  {n} {name}")

    if clean is not None and conditioned is not None:
        # The twins only exist in the conditioned PACS, so leave them out
        twins = {c["twin"] for c in conditioned["conditions"] if c["condition"] == "similar_names"}
        match = set(clean["patients"]) == set(conditioned["patients"]) - twins
        print(f"\nIDs match: {match}")

if __name__ == "__main__":
    main()