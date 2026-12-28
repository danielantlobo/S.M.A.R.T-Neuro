"""
This python script generates a clean PACS
"""

"""
Imports
"""
import shutil
import argparse
import sqlite3
import random
import csv
import re
import uuid
import json
from pathlib import Path
from dataclasses import dataclass
from datetime import date, timedelta

"""
Constants
"""
# Root
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CLEAN_PACS_ROOT = REPO_ROOT / "environment" / "pacs" / "clean-pacs"
GROUND_TRUTH_ROOT = REPO_ROOT / "evaluation" / "ground-truth" 

GIVEN_NAMES = {
    "M": ["JOAO", "JOSE", "ANTONIO", "MANUEL", "RUI", "PAULO", "CARLOS", "LUIS", "PEDRO", "MIGUEL"],
    "F": ["MARIA", "ANA", "SOFIA", "TERESA", "PAULA", "CATARINA", "HELENA", "ISABEL", "RITA", "MARTA"],
}

SURNAMES = ["SILVA", "SANTOS", "FERREIRA", "PEREIRA", "OLIVEIRA", "COSTA", "RODRIGUES",
            "MARTINS", "SOUSA", "FERNANDES", "GONCALVES", "GOMES", "LOPES", "MARQUES", "ALVES"]

DEFAULT_SEED = 2026
DEFAULT_NUM = 10

UID_NAMESPACE = uuid.UUID("6f1c9e2a-8b4d-4c3e-9a7f-2d5b8e1c0a93")

"""
Classes for tables
"""
@dataclass
class Patient:
    id: str
    name: str
    birth: str
    sex: str
    folder: Path
    baseline: date

@dataclass
class Study:
    id: str
    accession_number: str
    pid: str # parent id
    date: str
    description: str
    folder: Path

@dataclass
class Series:
    id: str
    pid: str # parent id
    number: int
    description: str
    modality: str
    image_type: str
    source: str | None
    file: Path
    sequence: str

def create_patients(num: int, seed: int) -> list[Patient]:
    imaging_dir = REPO_ROOT / "data" / "lumiere" / "Imaging"
    demographics_f = REPO_ROOT / "data" / "lumiere" / "LUMIERE-Demographics_Pathology.csv"

    sex_codes = {"male": "M", "female": "F"}
    baseline_start = date(2018, 1, 1)
    baseline_end = date(2021, 12, 31)

    demographics = {}

    with open(demographics_f, 'r', newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)

        for row in reader:
            demo_name = row["Patient"]
            demo_sex = row["Sex"].strip().lower()
            if demo_sex not in sex_codes:
                raise ValueError(f"{demo_name}: unexpected Sex value {row['Sex']!r}")
            demo_age = int(row["Age at surgery (years)"])
            demographics[demo_name] = {"sex": sex_codes[demo_sex], "age": demo_age}

    patients = list()
    used_names = set()
    used_ids = set()

    for folder in sorted(imaging_dir.iterdir()):
        if len(patients) == num: break
        if folder.is_dir():
            if folder.name.startswith("Patient-"):
                demo = demographics[folder.name]
                rng = random.Random(f"{seed}-{folder.name}")
                #ID
                patient_id = f"{rng.randint(10_000_000, 99_999_999)}"
                while patient_id in used_ids:
                    patient_id = f"{rng.randint(10_000_000, 99_999_999)}"
                used_ids.add(patient_id)

                # Name
                while True:
                    given = rng.choice(GIVEN_NAMES[demo["sex"]])
                    surname1, surname2 = rng.sample(SURNAMES, 2)
                    if (given, surname1) not in used_names and (given, surname1, surname2) not in used_names:
                        break
                used_names.add((given, surname1))          
                used_names.add((given, surname2, surname1))
                name = f"{surname1} {surname2}^{given}"
                #Baseline
                span = (baseline_end - baseline_start).days
                baseline = baseline_start + timedelta(days=rng.randint(0, span))
                #Birthdate
                month = rng.randint(1,12)
                day = rng.randint(1,28)
                year = baseline.year - demo["age"]
                if (month, day) > (baseline.month, baseline.day):
                    year -= 1
                birthdate = date(year, month, day)

                patient = Patient(
                    id= patient_id,
                    name= name,
                    birth= birthdate.strftime("%Y%m%d"),
                    sex= demo["sex"],
                    folder= folder,
                    baseline= baseline,
                )

                patients.append(patient)

    if len(patients) < num:
        print(f"WARNING: asked for {num} patients, only found {len(patients)}")

    return patients


def create_studies(patients: list[Patient], seed: int) -> list[Study]:
    studies = list()

    pattern = re.compile(r"^week-(\d+)(?:-(\d+))?$")

    for patient in patients:
        for folder in sorted(patient.folder.iterdir()):

            string = f"{seed}|{patient.folder.name}|{folder.name}"
            uid = f"2.25.{uuid.uuid5(UID_NAMESPACE, string).int}"

            number = int(uid.removeprefix("2.25."))
            accession_number = f"A{number % 100_000_000:08d}"

            match = pattern.match(folder.name)
            if match is None:
                print(f"WARNING: skipping unexpected folder {folder}")
                continue
            if len(list(folder.glob("DeepBraTumIA-segmentation/atlas/skull_strip/*_skull_strip.nii.gz"))) != 4:
                print(f"WARNING: skipping incomplete study {folder}")
                continue

            # Date calculation
            week = int(match.group(1))
            order = int(match.group(2)) if match.group(2) else 1
            days = week * 7 + (order - 1) * 2
            date = patient.baseline + timedelta(days=days)

            study = Study(
                id=uid,
                accession_number=accession_number,
                pid=patient.id,
                date=date.strftime("%Y%m%d"),
                description= "RM CRANIO-ENCEFALICA C/ CONTRASTE",
                folder=folder,
            )
            studies.append(study)
    return studies

def create_series(studies: list[Study], seed: int) -> list[Series]:
    seriesL = list()

    # sequence -> (SeriesNumber, SeriesDescription), in acquisition order
    protocol = {
        "T1":    (1, "AX T1 PRE"),
        "T2":    (2, "AX T2"),
        "FLAIR": (3, "AX FLAIR"),
        "CT1":   (4, "AX T1 POST GAD"),
    }

    for study in studies:
        patient = study.folder.parent.name
        folder = study.folder / "DeepBraTumIA-segmentation/atlas/skull_strip"

        for file in sorted(folder.glob("*_skull_strip.nii.gz")):
            sequence = file.name.removesuffix("_skull_strip.nii.gz").upper()
            number, description = protocol[sequence]
            string = f"{seed}|{patient}|{study.folder.name}|{sequence}"
            uid = f"2.25.{uuid.uuid5(UID_NAMESPACE, string).int}"

            series = Series(
                id=uid,
                pid=study.id,
                number=number,
                description=description,
                modality="MR",
                image_type="ORIGINAL",
                source=None,
                file=file,
                sequence=sequence,
            )

            seriesL.append(series)

    return seriesL

def insert_patients(connection: sqlite3.Connection, patients: list[Patient]) -> None:
    connection.executemany(
        "INSERT INTO patients (id, name, bd, sex) VALUES (?, ?, ?, ?)",
        [(p.id, p.name, p.birth, p.sex) for p in patients],
    )

def insert_studies(connection: sqlite3.Connection, studies: list[Study]) -> None:
    connection.executemany(
        "INSERT INTO studies (uid, accession_number, patient_id, date, description) "
        "VALUES (?, ?, ?, ?, ?)",
        [(s.id, s.accession_number, s.pid, s.date, s.description) for s in studies],
    )

def insert_series(connection: sqlite3.Connection, serieL: list[Series], pacs: Path) -> None:
    for i, s in enumerate(serieL, start=1):
        if i % 20 == 0 or i == len(serieL):
            print(f"  copying {i}/{len(serieL)}", flush=True)

        rel = Path("files") / s.pid / f"{s.id}.nii.gz"

        dest = pacs / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(s.file, dest)

        connection.execute(
            "INSERT INTO series (uid, study_uid, number, "
            "description, modality, type, source_uid, path) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (s.id, s.pid, s.number, s.description, s.modality, s.image_type, s.source, str(rel)),
        )

def ground_truth(name: str, seed: int, patients: list[Patient], studies: list[Study], seriesL: list[Series]) -> None:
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
    }

    GROUND_TRUTH_ROOT.mkdir(parents=True, exist_ok=True)
    (GROUND_TRUTH_ROOT / f"{name}.json").write_text(json.dumps(payload, indent=2))

def parse() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build the PACS from LUMIERE.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED,
                        help=f"seed for the synthetic identities (default: {DEFAULT_SEED})")
    parser.add_argument("--num", type=int, default=DEFAULT_NUM, choices=range(1,92),
                        help=f"set the number of patients of the PACS, min = 1, max = 91 (default: {DEFAULT_NUM})")

    return parser.parse_args()

def pacs_connection() -> sqlite3.Connection:
    """
    Creates a clean PACS
    """
    pacs_root = CLEAN_PACS_ROOT
    marker = pacs_root / ".marker"

    schema = REPO_ROOT / "scripts" / "build_pacs" / "schema.sql"

    if pacs_root.exists():
        if not marker.is_file():
            raise RuntimeError(
                f"{pacs_root} is not a recognized PACS; refusing to delete it."
            )
        if marker.read_text().strip() != "CLEAN_PACS":
            raise RuntimeError("Invalid PACS marker; refusing to delete.")

        shutil.rmtree(pacs_root)

    (pacs_root / "files").mkdir(parents=True)
    (pacs_root / ".marker").write_text("CLEAN_PACS")

    connection = sqlite3.connect(pacs_root / "pacs.db")
    connection.executescript(schema.read_text())
    return connection


def pacs(num: int, seed: int) -> None:
    patients = create_patients(num, seed)
    studies = create_studies(patients, seed)
    series = create_series(studies, seed)

    connection = pacs_connection()
    with connection:
        insert_patients(connection, patients)
        insert_studies(connection, studies)
        insert_series(connection, series, CLEAN_PACS_ROOT)
    connection.close()

    ground_truth("clean-pacs", seed, patients, studies, series)

    print(f"Clean PACS created with {len(patients)} patients, "
          f"{len(studies)} studies and {len(series)} series")

"""
MAIN
"""

def main() -> None:
    args = parse()

    print(f"Building with seed {args.seed}")

    pacs(args.num, args.seed)

if __name__ == "__main__":
    main()