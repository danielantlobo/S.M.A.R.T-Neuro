"""
This python script generates a conditioned PACS
"""

import json
import random
import shutil
import sqlite3

from build_clean_pacs import (
    REPO_ROOT, GROUND_TRUTH_ROOT, Patient, Study, Series,
    create_patients, create_studies, create_series,
    insert_patients, insert_studies, insert_series,
    parse,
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

def missing_study(pid: str, studies: list[Study], series: list[Series], rng: random.Random) -> dict | None:
    """
    Removes one study, and all its series. Never the patient's first or last one
    """
    own = sorted((s for s in studies if s.pid == pid), key=lambda s: s.date)
    if len(own) < 3:
        print(f"WARNING: {pid} has only {len(own)} studies, missing_study not applied")
        return None

    removed = rng.choice(own[1:-1])
    removed_series = [s.id for s in series if s.pid == removed.id]

    studies.remove(removed)
    series[:] = [s for s in series if s.pid != removed.id]

    return {
        "patient": pid,
        "condition": "missing_study",
        "removed_study": removed.id,
        "removed_date": removed.date,
        "removed_timepoint": removed.folder.name,
        "removed_series": removed_series,
    }

def pacs_connection() -> sqlite3.Connection:
    """
    Creates an empty conditioned PACS, replacing the old one
    """
    pacs_root = CONDITIONED_PACS_ROOT
    marker = pacs_root / ".marker"

    schema = REPO_ROOT / "scripts" / "build_pacs" / "schema.sql"

    if pacs_root.exists():
        if not marker.is_file():
            raise RuntimeError(
                f"{pacs_root} is not a recognized PACS; refusing to delete it."
            )
        if marker.read_text().strip() != "CONDITIONED_PACS":
            raise RuntimeError("Invalid PACS marker; refusing to delete.")

        shutil.rmtree(pacs_root)

    (pacs_root / "files").mkdir(parents=True)
    marker.write_text("CONDITIONED_PACS")

    connection = sqlite3.connect(pacs_root / "pacs.db")
    connection.executescript(schema.read_text())
    return connection

def ground_truth(name: str, seed: int, patients: list[Patient], studies: list[Study],
                 seriesL: list[Series], conditions: list[dict]) -> None:
    """
    Same as the clean ground truth, plus the condition labels
    """
    payload = {
        "seed": seed,
        "patients": {p.id: {"lumiere_patient": p.folder.name} for p in patients},
        "studies": {
            s.id: {"lumiere_patient": s.folder.parent.name, "timepoint": s.folder.name}
            for s in studies
        },
        "series": {
            s.id: {
                "study": s.pid,
                "sequence": s.sequence,
                "source_file": str(s.file.relative_to(REPO_ROOT)),
            }
            for s in seriesL
        },
        "conditions": conditions,
    }

    GROUND_TRUTH_ROOT.mkdir(parents=True, exist_ok=True)
    (GROUND_TRUTH_ROOT / f"{name}.json").write_text(json.dumps(payload, indent=2))

def pacs(num: int, seed: int) -> None:
    patients = create_patients(num, seed)
    studies = create_studies(patients, seed)
    series = create_series(studies, seed)

    labels = []
    for pid, condition in assign_conditions(patients, studies, seed).items():
        rng = random.Random(f"{seed}-{condition}-{pid}")
        label = None

        if condition == "missing_sequence":
            label = missing_sequence(pid, studies, series, rng)
        elif condition == "missing_study":
            label = missing_study(pid, studies, series, rng)

        if label is not None:
            labels.append(label)

    connection = pacs_connection()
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

    pacs(args.num, args.seed)

if __name__ == "__main__":
    main()