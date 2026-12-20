"""
This python script generates the synthetic PACS
"""

import argparse
import shutil
import sqlite3
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA = Path(__file__).with_name("schema.sql")

# Defaults: used if no flag is given
LUMIERE_ROOT = REPO_ROOT / "data" / "lumiere" / "Imaging"
PACS_ROOT = REPO_ROOT / "environment" / "pacs"

def create_pacs(pacs_root: Path) -> sqlite3.Connection:
    """Start from an empty PACS every time, so rebuilds are reproducible."""
    if pacs_root.exists():
        if not (pacs_root / "pacs.db").exists(): # Check for pacs.db file
            raise RuntimeError(f"{pacs_root} exists but isn't a PACS; not deleting it.")
        shutil.rmtree(pacs_root)
    (pacs_root / "files").mkdir(parents=True)

    connection = sqlite3.connect(pacs_root / "pacs.db")
    connection.executescript(SCHEMA.read_text())
    return connection

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build the synthetic PACS from LUMIERE.")
    parser.add_argument("--lumiere", type=Path, default=LUMIERE_ROOT,
                        help=f"LUMIERE Imaging folder (default: {LUMIERE_ROOT})")
    parser.add_argument("--out", type=Path, default=PACS_ROOT,
                        help=f"PACS root to (re)create (default: {PACS_ROOT})")
    return parser.parse_args()

def main() -> None:
    args = parse_args()
    if not args.lumiere.is_dir():
        raise SystemExit(f"LUMIERE folder not found: {args.lumiere}")
    connection = create_pacs(args.out)
    connection.close()
    print(f"Empty PACS created at {args.out}")

if __name__ == "__main__":
    main()
