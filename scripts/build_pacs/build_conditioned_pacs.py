"""
This python script generates a conditioned PACS
"""

import random

from build_clean_pacs import (
    REPO_ROOT, Patient, Study, Series,
    create_patients, create_studies, create_series,
    insert_patients, insert_studies, insert_series,
    pacs_connection, ground_truth, parse,
)

"""
Constants
"""
CONDITIONED_PACS_ROOT = REPO_ROOT / "environment" / "pacs" / "conditioned-pacs"

CONDITIONS = [
    "missing_sequence",
    "missing_study",
    "non_standard_naming",
    "repeated_series",
    "similar_names",
    "close_studies",
    "other_studies",
]

def assign_conditions(patients: list[Patient], studies: list[Study], seed: int) -> dict[str, str]:
    """
    Gives each patient one condition, spread evenly. Returns {patient id: condition}
    """
    with_studies = {s.pid for s in studies}
    ids = [p.id for p in patients if p.id in with_studies]

    random.Random(f"{seed}-conditions").shuffle(ids)
    return {pid: CONDITIONS[i % len(CONDITIONS)] for i, pid in enumerate(ids)}

"""
Conditions: each one changes the lists and returns a label saying what changed
"""
def missing_sequence(pid: str, studies: list[Study], series: list[Series], rng: random.Random) -> dict:
    """
    Removes one series from one of the patient's studies
    """
    study = rng.choice([s for s in studies if s.pid == pid])
    removed = rng.choice([s for s in series if s.pid == study.id])
    series.remove(removed)

    return {
        "patient": pid,
        "condition": "missing_sequence",
        "study": study.id,
        "removed_series": removed.id,
        "removed_sequence": removed.sequence,
    }

def conditioned_pacs(num: int, seed: int) -> None:
    patients = create_patients(num, seed)
    studies = create_studies(patients, seed)
    series = create_series(studies, seed)

    labels = []
    for pid, condition in assign_conditions(patients, studies, seed).items():
        rng = random.Random(f"{seed}-{condition}-{pid}")
        if condition == "missing_sequence":
            labels.append(missing_sequence(pid, studies, series, rng))

    connection = pacs_connection(CONDITIONED_PACS_ROOT, "CONDITIONED_PACS")
    with connection:
        insert_patients(connection, patients)
        insert_studies(connection, studies)
        insert_series(connection, series, CONDITIONED_PACS_ROOT)
    connection.close()

    ground_truth("conditioned-pacs", seed, patients, studies, series, labels)

    print(f"Conditioned PACS created with {len(patients)} patients, "
          f"{len(studies)} studies and {len(series)} series")
    print(f"Conditions applied: {len(labels)}")

"""
MAIN
"""
def main() -> None:
    args = parse()

    print(f"Building with seed {args.seed}")

    conditioned_pacs(args.num, args.seed)

if __name__ == "__main__":
    main()