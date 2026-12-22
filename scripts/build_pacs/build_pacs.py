"""
This python script generates the synthetic PACS
"""

import argparse
import shutil
import sqlite3
import re
import random
import csv
import json
import uuid
from datetime import date, timedelta
from dataclasses import dataclass
from pathlib import Path

"""
Constants
"""
REPO_ROOT = Path(__file__).resolve().parents[2] # Path to root
SCHEMA = Path(__file__).with_name("schema.sql") # Path to schema.sql

# Defaults: used if no flags are given
LUMIERE_ROOT = REPO_ROOT / "data" / "lumiere" / "Imaging" # Path to lumiere dataset
PACS_ROOT = REPO_ROOT / "environment" / "pacs" # Path to the place the synthetic PACS'll be created

# Demographics table from the LUMIERE collection, kept next to the Imaging folder.
DEMOGRAPHICS_FILE = "LUMIERE-Demographics_Pathology.csv"

# LUMIERE's sex values -> DICOM PatientSex codes
SEX_CODES = {"female": "F", "male": "M"}

SEQUENCE_FILES = {
    "T1":    "DeepBraTumIA-segmentation/atlas/skull_strip/t1_skull_strip.nii.gz",
    "CT1":   "DeepBraTumIA-segmentation/atlas/skull_strip/ct1_skull_strip.nii.gz",
    "T2":    "DeepBraTumIA-segmentation/atlas/skull_strip/t2_skull_strip.nii.gz",
    "FLAIR": "DeepBraTumIA-segmentation/atlas/skull_strip/flair_skull_strip.nii.gz",
}

TIMEPOINT_RE = re.compile(r"^week-(\d+)(?:-(\d+))?$")

BASELINE_START = date(2018, 1, 1)
BASELINE_END = date(2021, 12, 31)
DAYS_BETWEEN_SAME_WEEK_SCANS = 2

SEED = 2026

GIVEN_NAMES = {    
    "M": ["JOAO", "JOSE", "ANTONIO", "MANUEL", "RUI", "PAULO", "CARLOS", "LUIS", "PEDRO", "MIGUEL"],
    "F": ["MARIA", "ANA", "SOFIA", "TERESA", "PAULA", "CATARINA", "HELENA", "ISABEL", "RITA", "MARTA"],
}

SURNAMES = ["SILVA", "SANTOS", "FERREIRA", "PEREIRA", "OLIVEIRA", "COSTA", "RODRIGUES",
            "MARTINS", "SOUSA", "FERNANDES", "GONCALVES", "GOMES", "LOPES", "MARQUES", "ALVES"]

# StudyDescription (0008,1030): the exam name, as the hospital's RIS would set it.
STUDY_DESCRIPTION = "RM CRANIO-ENCEFALICA C/ CONTRASTE"

# The four series of every study, in acquisition order.
# Position in the list -> SeriesNumber (0020,0011): 1, 2, 3, 4.
# (LUMIERE sequence, SeriesDescription (0008,103E) as the scanner writes it)
SERIES_PROTOCOL = [
    ("T1",    "AX T1 PRE"),
    ("T2",    "AX T2"),
    ("FLAIR", "AX FLAIR"),
    ("CT1",   "AX T1 POST GAD"),
]

# Fixed namespace for deterministic UIDs (any constant UUID works; never change it).
UID_NAMESPACE = uuid.UUID("6f1c9e2a-8b4d-4c3e-9a7f-2d5b8e1c0a93")

"""
Dataclasses
"""
@dataclass
class TimePoint:
    """Represents one LUMIERE timepoint folder"""
    folder: Path # Path to folder containting the timepoint's files
    week: int # Week number
    order_in_week: int # Position of time point within the week

    @property
    def name(self) -> str: # Enables access to timepoint's folder name as an attribute
        return self.folder.name

    def sequence_paths(self) -> dict[str, Path]: # Returns the absolute paths for each sequence, in dictionary format
        return {seq: self.folder / rel for seq, rel in SEQUENCE_FILES.items()}

    def is_complete(self) -> bool: # Checks if all expected sequence files exist and are regular files
        return all(p.is_file() for p in self.sequence_paths().values())

@dataclass
class Demographics:
    sex: str # 'M' | 'F'
    age: int # age at surgery = age on the baseline date

@dataclass
class Identity:
    lumiere_patient: str # 'Patient-001'
    patient_id: str # (0010,0020)
    patient_name: str # (0010,0010) 'SURNAME^GIVEN'
    sex: str # (0010,0040) 'M' | 'F'
    birth_date: date # (0010,0030)
    baseline: date # date of the week-0 scan


"""
Reading LUMIERE
"""
def find_patients(imaging_dir:Path) -> list[Path]:
    """Goes through all folders in the Imaging directory and returns an ordered list of all absolute Patient's paths"""
    return sorted(p for p in imaging_dir.iterdir() if p.is_dir() and p.name.startswith("Patient-"))

def find_timepoints(patient_dir: Path) -> list[TimePoint]:
    """Goes through all Patient's folders and returns an ordered list of all timepoints it found"""
    timepoints = []
    for folder in patient_dir.iterdir():
        if not folder.is_dir():
            continue
        match = TIMEPOINT_RE.match(folder.name)
        if match is None:
            print(f"WARNING: skipping unexpected folder {folder}")
            continue
        week = int(match.group(1))
        order = int(match.group(2)) if match.group(2) else 1
        timepoints.append(TimePoint(folder, week, order))
    return sorted(timepoints, key=lambda tp: (tp.week, tp.order_in_week))

def load_demographics(csv_path: Path) -> dict[str, Demographics]:
    """{'Patient-001': Demographics(sex='F', age=57), ...} from LUMIERE's table."""
    demographics = {}
    with csv_path.open(newline="") as f:
        for row in csv.DictReader(f):
            patient = row["Patient"]
            sex = row["Sex"].strip().lower()
            if sex not in SEX_CODES:
                raise ValueError(f"{patient}: unexpected Sex value {row['Sex']!r}")
            demographics[patient] = Demographics(
                sex=SEX_CODES[sex],
                age=int(row["Age at surgery (years)"]),
            )
    return demographics


"""
Crafting Identities
"""
def study_date(identity: Identity, tp: TimePoint) -> date:
    """Real-world date of a time point: baseline + weeks (+ a gap for same-week scans)."""
    days = tp.week * 7 + (tp.order_in_week - 1) * DAYS_BETWEEN_SAME_WEEK_SCANS
    return identity.baseline + timedelta(days=days)

def dicom_date(d: date) -> str:
    """DICOM DA format: YYYYMMDD."""
    return d.strftime("%Y%m%d")

def years_before(d: date, years: int) -> date:
    """The same calendar day `years` earlier (29 Feb -> 28 Feb in non-leap years)."""
    try:
        return d.replace(year=d.year - years)
    except ValueError:
        return d.replace(year=d.year - years, day=28)

def make_identity(lumiere_patient: str, demo: Demographics, seed: int) -> Identity:
    """A made-up identity for one LUMIERE patient, with their real sex and age."""
    rng = random.Random(f"{seed}-{lumiere_patient}")

    given = rng.choice(GIVEN_NAMES[demo.sex])
    surname1, surname2 = rng.sample(SURNAMES, 2)

    span = (BASELINE_END - BASELINE_START).days
    baseline = BASELINE_START + timedelta(days=rng.randint(0, span))

    # Latest possible birth date for this age is exactly `age` years before baseline;
    # going back up to 364 more days keeps the age the same but varies the birthday.
    birth_date = years_before(baseline, demo.age) - timedelta(days=rng.randint(0, 364))

    return Identity(
        lumiere_patient=lumiere_patient,
        patient_id=f"{rng.randint(10_000_000, 99_999_999)}",
        patient_name=f"{surname1} {surname2}^{given}",
        sex=demo.sex,
        birth_date=birth_date,
        baseline=baseline,
    )

def make_uid(seed: int, *parts: str) -> str:
    """Deterministic DICOM UID: the same seed and parts give the same UID on every build."""
    name = "|".join([str(seed), *parts])
    return f"2.25.{uuid.uuid5(UID_NAMESPACE, name).int}"

"""
Filling the database
"""
def insert_patient(connection: sqlite3.Connection, identity: Identity) -> None:
    """One row in the patients table."""
    connection.execute(
        "INSERT INTO patients (patient_id, patient_name, birth_date, sex) VALUES (?, ?, ?, ?)",
        (identity.patient_id, identity.patient_name, dicom_date(identity.birth_date), identity.sex),
    )

def insert_study(conn: sqlite3.Connection, identity: Identity, tp: TimePoint, seed: int) -> str:
    """One row in the studies table. Returns the new StudyInstanceUID."""
    study_uid = make_uid(seed, identity.lumiere_patient, tp.name)
    conn.execute(
        "INSERT INTO studies (study_instance_uid, patient_id, study_date, study_description) "
        "VALUES (?, ?, ?, ?)",
        (study_uid, identity.patient_id, dicom_date(study_date(identity, tp)), STUDY_DESCRIPTION),
    )
    return study_uid

def insert_series(conn: sqlite3.Connection, identity: Identity, study_uid: str,
                  tp: TimePoint, sequence: str, description: str, number: int,
                  seed: int) -> str:
    """Copy one image into the PACS and add its row to the series table.
    Returns the new SeriesInstanceUID."""
    series_uid = make_uid(seed, identity.lumiere_patient, tp.name, sequence)
    rel_path = Path("files") / identity.patient_id / study_uid / f"{series_uid}.nii.gz"

    dest = PACS_ROOT / rel_path
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(tp.sequence_paths()[sequence], dest)

    conn.execute(
        "INSERT INTO series (series_instance_uid, study_instance_uid, series_number, "
        "series_description, modality, image_type, source_series_uid, file_path) "
        "VALUES (?, ?, ?, ?, 'MR', 'ORIGINAL', NULL, ?)",
        (series_uid, study_uid, number, description, str(rel_path)),
    )
    return series_uid

def write_ground_truth(seed: int, patients: dict, studies: dict, series: dict) -> None:
    """Hidden answer key mapping the PACS back to LUMIERE. Never read by the platform."""
    payload = {"seed": seed, "patients": patients, "studies": studies, "series": series}
    (PACS_ROOT / "ground_truth.json").write_text(json.dumps(payload, indent=2))


"""
Writing the PACS
"""
def create_pacs(pacs_root: Path) -> sqlite3.Connection:
    """Creates a fresh PACS (Picture Archiving and Communication System) environment"""
    marker = pacs_root / ".pacs_marker"

    if pacs_root.exists():
        if not marker.is_file():
            raise RuntimeError(
                f"{pacs_root} is not a recognized PACS; refusing to delete it."
            )

        if marker.read_text().strip() != "PACS":
            raise RuntimeError("Invalid PACS marker; refusing to delete.")

        shutil.rmtree(pacs_root)

    (pacs_root / "files").mkdir(parents=True)
    (pacs_root / ".pacs_marker").write_text("PACS")

    connection = sqlite3.connect(pacs_root / "pacs.db")
    connection.executescript(SCHEMA.read_text())
    return connection

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build the PACS from LUMIERE.")
    parser.add_argument("--seed", type=int, default=SEED,
                        help=f"seed for the synthetic identities (default: {SEED})")

    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if not LUMIERE_ROOT.is_dir():
        raise SystemExit(f"LUMIERE folder not found: {LUMIERE_ROOT}")
    
    connection = create_pacs(PACS_ROOT)
    demographics = load_demographics(LUMIERE_ROOT.parent / DEMOGRAPHICS_FILE)

    print(f"Building with seed {args.seed}")
    gt_patients, gt_studies, gt_series = {}, {}, {}

    with connection:
        for patient_dir in find_patients(LUMIERE_ROOT):
            if patient_dir.name not in demographics:
                raise RuntimeError(f"{patient_dir.name} is missing from {DEMOGRAPHICS_FILE}")
            identity = make_identity(patient_dir.name, demographics[patient_dir.name], args.seed)
            if identity.patient_id in gt_patients:
                raise RuntimeError(f"Duplicate PatientID {identity.patient_id}; change SEED.")
            gt_patients.add(identity.patient_id)

            insert_patient(connection, identity)
            gt_patients[identity.patient_id] = {"lumiere_patient": identity.lumiere_patient}
            print(f"{identity.lumiere_patient} -> {identity.patient_id}  {identity.patient_name}  "
                  f"{identity.sex}  born {dicom_date(identity.birth_date)}")

            for tp in find_timepoints(patient_dir):
                if not tp.is_complete():
                    print(f"  {tp.name:12} skipped (missing sequences)")
                    continue
                study_uid = insert_study(connection, identity, tp, args.seed)
                gt_studies[study_uid] = {
                    "lumiere_patient": identity.lumiere_patient,
                    "timepoint": tp.name,
                }
                for number, (sequence, description) in enumerate(SERIES_PROTOCOL, start=1):
                    series_uid = insert_series(connection, identity, study_uid, tp,
                                  sequence, description, number, args.seed)
                    gt_series[series_uid] = {
                        "lumiere_patient": identity.lumiere_patient,
                        "timepoint": tp.name,
                        "sequence": sequence,
                        "source_file": str(tp.sequence_paths()[sequence].relative_to(LUMIERE_ROOT)),
                    }
                print(f"  {tp.name:12} -> study {dicom_date(study_date(identity, tp))}, "
                      f"{len(SERIES_PROTOCOL)} series")

    write_ground_truth(args.seed, gt_patients, gt_studies, gt_series)
    connection.close()
    print(f"Empty PACS created at {PACS_ROOT}")

if __name__ == "__main__":
    main()