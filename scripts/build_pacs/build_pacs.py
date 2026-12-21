"""
This python script generates the synthetic PACS
"""

import argparse
import shutil
import sqlite3
import re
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

    for patient_dir in find_patients(args.lumiere):
        print(patient_dir.name)
        for tp in find_timepoints(patient_dir):
            status = "complete" if tp.is_complete() else "INCOMPLETE"
            print(f"  {tp.name:12} week {tp.week:3}  scan {tp.order_in_week}  {status}")

    connection.close()
    print(f"Empty PACS created at {args.out}")

if __name__ == "__main__":
    main()
