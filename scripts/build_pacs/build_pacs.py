"""
This python script generates the synthetic PACS
"""

import argparse
import shutil
import sqlite3
import re
import random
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

SEQUENCE_FILES = {
    "T1":    "DeepBraTumIA-segmentation/atlas/skull_strip/t1_skull_strip.nii.gz",
    "CT1":   "DeepBraTumIA-segmentation/atlas/skull_strip/ct1_skull_strip.nii.gz",
    "T2":    "DeepBraTumIA-segmentation/atlas/skull_strip/t2_skull_strip.nii.gz",
    "FLAIR": "DeepBraTumIA-segmentation/atlas/skull_strip/flair_skull_strip.nii.gz",
}

TIMEPOINT_RE = re.compile(r"^week-(\d+)(?:-(\d+))?$")

BASELINE_START = date(2018, 1, 1)
BASELINE_END = date(2021, 12, 31)
AGE_RANGE = (40, 80)
DAYS_BETWEEN_SAME_WEEK_SCANS = 2

SEED = 2026

GIVEN_NAMES = {    
    "M": ["JOAO", "JOSE", "ANTONIO", "MANUEL", "RUI", "PAULO", "CARLOS", "LUIS", "PEDRO", "MIGUEL"],
    "F": ["MARIA", "ANA", "SOFIA", "TERESA", "PAULA", "CATARINA", "HELENA", "ISABEL", "RITA", "MARTA"],
}

SURNAMES = ["SILVA", "SANTOS", "FERREIRA", "PEREIRA", "OLIVEIRA", "COSTA", "RODRIGUES",
            "MARTINS", "SOUSA", "FERNANDES", "GONCALVES", "GOMES", "LOPES", "MARQUES", "ALVES"]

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
    """Goes through all folders in the Imaging directory and returns an ordered list of all absolute Paths it found to Patients"""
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

def make_identity(lumiere_patient: str) -> Identity:
    """A made-up identity for one LUMIERE patient, the same on every build."""
    rng = random.Random(f"{SEED}-{lumiere_patient}")

    sex = rng.choice(["M", "F"])
    given = rng.choice(GIVEN_NAMES[sex])
    surname1, surname2 = rng.sample(SURNAMES, 2)

    span = (BASELINE_END - BASELINE_START).days
    baseline = BASELINE_START + timedelta(days=rng.randint(0, span))
    age_days = rng.randint(AGE_RANGE[0] * 365, AGE_RANGE[1] * 365)

    return Identity(
        lumiere_patient=lumiere_patient,
        patient_id=f"{rng.randint(10_000_000, 99_999_999)}",
        patient_name=f"{surname1} {surname2}^{given}",
        sex=sex,
        birth_date=baseline - timedelta(days=age_days),
        baseline=baseline,
    )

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

        if marker.read_text().strip() != "SYNTHETIC_PACS":
            raise RuntimeError("Invalid PACS marker; refusing to delete.")

        shutil.rmtree(pacs_root)

    (pacs_root / "files").mkdir(parents=True)
    (pacs_root / ".pacs_marker").write_text("SYNTHETIC_PACS")

    connection = sqlite3.connect(pacs_root / "pacs.db")
    connection.executescript(SCHEMA.read_text())
    return connection

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build the synthetic PACS from LUMIERE.")
    parser.add_argument(
        "--lumiere",
        type=Path,
        default=LUMIERE_ROOT,
        help=f"LUMIERE Imaging folder (default: {LUMIERE_ROOT})"
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=PACS_ROOT,
        help=f"PACS root to (re)create (default: {PACS_ROOT})"
    )

    return parser.parse_args()

def main() -> None:
    args = parse_args()
    if not args.lumiere.is_dir():
        raise SystemExit(f"LUMIERE folder not found: {args.lumiere}")
    connection = create_pacs(args.out)

    seen_ids = set()
    for patient_dir in find_patients(args.lumiere):
        identity = make_identity(patient_dir.name)
        if identity.patient_id in seen_ids:
            raise RuntimeError(f"Duplicate PatientID {identity.patient_id}; change SEED.")
        seen_ids.add(identity.patient_id)

        print(f"{identity.lumiere_patient} -> {identity.patient_id}  {identity.patient_name}  "
              f"{identity.sex}  born {dicom_date(identity.birth_date)}")
        for tp in find_timepoints(patient_dir):
            status = "complete" if tp.is_complete() else "INCOMPLETE"
            print(f"  {tp.name:12} -> StudyDate {dicom_date(study_date(identity, tp))}  {status}")

    connection.close()
    print(f"Empty PACS created at {args.out}")

if __name__ == "__main__":
    main()