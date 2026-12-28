"""
This python script generates a conditioned PACS
"""

import json
import random
import shutil
import sqlite3
import uuid
import nibabel as nib
import numpy as np
from dataclasses import replace
from datetime import datetime, timedelta

from build_clean_pacs import (
    REPO_ROOT, GROUND_TRUTH_ROOT, UID_NAMESPACE, SURNAMES, Patient, Study, Series,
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
    "other_studies",
]

# How different scanners / sites could name the same four sequences
NAMING_STYLES = {
    "siemens": {
        "T1":    (2, "t1_mprage_tra_p2_iso"),
        "T2":    (3, "t2_tse_tra_3mm"),
        "FLAIR": (4, "t2_tirm_tra_dark-fluid"),
        "CT1":   (5, "t1_mprage_tra_p2_iso_GD"),
    },
    "ge": {
        "T1":    (2, "Ax T1 FSPGR"),
        "T2":    (4, "Ax T2 FRFSE"),
        "FLAIR": (3, "Ax T2 FLAIR"),
        "CT1":   (5, "Ax T1 FSPGR +C"),
    },
    "philips": {
        "T1":    (101, "sT1W_3D_TFE"),
        "T2":    (301, "T2W_TSE_ax"),
        "FLAIR": (201, "FLAIR_longTR"),
        "CT1":   (401, "sT1W_3D_TFE_GD"),
    },
    "portuguese": {
        "T1":    (1, "T1 AXIAL SEM CONTRASTE"),
        "T2":    (2, "T2 AXIAL"),
        "FLAIR": (3, "FLAIR AXIAL"),
        "CT1":   (4, "T1 AXIAL POS GADO"),
    },
}

# Empty image used for the exams that LUMIERE doesn't have
PLACEHOLDER = REPO_ROOT / "data" / "placeholder" / "empty.nii.gz"

# (StudyDescription, Modality, [SeriesDescription, ...])
SPINE_MRI = ("RM COLUNA LOMBAR", "MR", ["SAG T1", "SAG T2", "AX T2"])
OTHER_EXAMS = [
    ("TC TORAX C/ CONTRASTE", "CT", ["TORAX AXIAL 5.0 MM", "PULMAO AXIAL 1.0 MM"]),
    ("TC ABDOMINO-PELVICA", "CT", ["ABDOMEN AXIAL 5.0 MM"]),
    ("ECOGRAFIA ABDOMINAL", "US", ["ABDOMEN"]),
    ("RX TORAX", "DX", ["TORAX PA"]),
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

def non_standard_naming(pid: str, studies: list[Study], series: list[Series], rng: random.Random) -> dict:
    """
    Renames all of the patient's series, with a different naming style in each study
    """
    own = sorted((s for s in studies if s.pid == pid), key=lambda s: s.date)
    styles = rng.sample(list(NAMING_STYLES), 2)

    study_styles = {}
    renamed = {}
    for i, study in enumerate(own):
        style = styles[i % len(styles)]
        study_styles[study.id] = style

        for s in series:
            if s.pid == study.id:
                number, new = NAMING_STYLES[style][s.sequence]
                renamed[s.id] = {"from": s.description, "to": new, "number": number}
                s.description = new
                s.number = number

    return {
        "patient": pid,
        "condition": "non_standard_naming",
        "study_styles": study_styles,
        "renamed_series": renamed,
    }

def repeated_series(pid: str, studies: list[Study], series: list[Series], rng: random.Random, seed: int) -> dict:
    """
    Duplicates one series in one of the patient's studies, as if it had been scanned twice
    """
    study = rng.choice([s for s in studies if s.pid == pid])
    in_study = [s for s in series if s.pid == study.id]
    original = rng.choice(in_study)

    repeat = replace(
        original,
        id=f"2.25.{uuid.uuid5(UID_NAMESPACE, f'{seed}|{original.id}|repeat').int}",
        number=max(s.number for s in in_study) + 1,
    )
    series.append(repeat)

    return {
        "patient": pid,
        "condition": "repeated_series",
        "study": study.id,
        "original_series": original.id,
        "repeated_series": repeat.id,
        "sequence": original.sequence,
    }

def similar_names(pid: str, patients: list[Patient], studies: list[Study], series: list[Series],
                  rng: random.Random, seed: int) -> dict | None:
    """
    Adds a different patient with a near-identical name. Their images come from another LUMIERE patient
    """
    target = next(p for p in patients if p.id == pid)

    # Whose images the twin gets: same sex if possible
    with_studies = {s.pid for s in studies}
    others = [p for p in patients if p.id != pid and p.id in with_studies]
    if not others:
        print(f"WARNING: no other patient to build a twin from, similar_names not applied to {pid}")
        return None
    donor = rng.choice([p for p in others if p.sex == target.sex] or others)

    # Name: swap the surnames, or change the second one
    surnames, given = target.name.split("^")
    surname1, surname2 = surnames.split(" ")
    difference = rng.choice(["swapped_surnames", "different_second_surname"])
    if difference == "swapped_surnames":
        name = f"{surname2} {surname1}^{given}"
    else:
        new_surname = rng.choice([s for s in SURNAMES if s not in (surname1, surname2)])
        name = f"{surname1} {new_surname}^{given}"

    # New ID, not used by anyone else
    used = {p.id for p in patients}
    twin_id = f"{rng.randint(10_000_000, 99_999_999)}"
    while twin_id in used:
        twin_id = f"{rng.randint(10_000_000, 99_999_999)}"

    # Move the donor's dates, so the twin and the donor don't share them
    shift = timedelta(days=rng.randint(30, 300))
    birth = datetime.strptime(donor.birth, "%Y%m%d") + shift

    twin = replace(
        target,
        id=twin_id,
        name=name,
        birth=birth.strftime("%Y%m%d"),
        folder=donor.folder,
        baseline=donor.baseline + shift,
    )

    # A different seed gives the twin's studies and series their own UIDs
    twin_seed = f"{seed}-twin-{pid}"
    twin_studies = create_studies([twin], twin_seed)
    twin_series = create_series(twin_studies, twin_seed)

    patients.append(twin)
    studies.extend(twin_studies)
    series.extend(twin_series)

    return {
        "patient": pid,
        "condition": "similar_names",
        "patient_name": target.name,
        "twin": twin.id,
        "twin_name": twin.name,
        "difference": difference,
        "twin_images_from": donor.id,
    }

def other_studies(pid: str, patients: list[Patient], studies: list[Study], series: list[Series],
                  rng: random.Random, seed: int) -> dict:
    """
    Adds two non-brain studies: a spine MRI after the last brain MRI, and another exam in between
    """
    if not PLACEHOLDER.is_file():
        PLACEHOLDER.parent.mkdir(parents=True, exist_ok=True)
        nib.save(nib.Nifti1Image(np.zeros((8, 8, 8), dtype=np.int16), np.eye(4)), PLACEHOLDER)

    patient = next(p for p in patients if p.id == pid)
    dates = sorted(datetime.strptime(s.date, "%Y%m%d") for s in studies if s.pid == pid)
    first, last = dates[0], dates[-1]

    exams = [
        (SPINE_MRI, last + timedelta(days=rng.randint(5, 30))),
        (rng.choice(OTHER_EXAMS), first + timedelta(days=rng.randint(0, (last - first).days))),
    ]

    added = {}
    for (description, modality, series_descriptions), day in exams:
        string = f"{seed}|{pid}|other|{description}"
        uid = f"2.25.{uuid.uuid5(UID_NAMESPACE, string).int}"
        number = int(uid.removeprefix("2.25."))
        accession_number = f"A{number % 100_000_000:08d}"

        study = Study(
            id=uid,
            accession_number=accession_number,
            pid=pid,
            date=day.strftime("%Y%m%d"),
            description=description,
            folder=patient.folder / "not-in-lumiere", # not a real folder, only for the ground truth
        )
        studies.append(study)
        added[study.id] = {"description": description, "modality": modality, "date": study.date}

        for number, series_description in enumerate(series_descriptions, start=1):
            series.append(Series(
                id=f"2.25.{uuid.uuid5(UID_NAMESPACE, f'{string}|{number}').int}",
                pid=study.id,
                number=number,
                description=series_description,
                modality=modality,
                image_type="ORIGINAL",
                source=None,
                file=PLACEHOLDER,
                sequence="OTHER",
            ))

    return {
        "patient": pid,
        "condition": "other_studies",
        "added_studies": added,
    }


def ground_truth(name: str, seed: int, patients: list[Patient], studies: list[Study],
                 seriesL: list[Series], conditions: list[dict]) -> None:
    """
    Same as the clean ground truth, plus the condition labels
    """
    payload = {
        "seed": seed,
        "patients": {p.id: {"lumiere_patient": p.folder.name} for p in patients},
        "studies": {
            s.id: {"accession_number": s.accession_number, "lumiere_patient": s.folder.parent.name, "timepoint": s.folder.name}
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
        elif condition == "non_standard_naming":
            label = non_standard_naming(pid, studies, series, rng)
        elif condition == "repeated_series":
            label = repeated_series(pid, studies, series, rng, seed)
        elif condition == "similar_names":
            label = similar_names(pid, patients, studies, series, rng, seed)
        elif condition == "other_studies":
            label = other_studies(pid, patients, studies, series, rng, seed)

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