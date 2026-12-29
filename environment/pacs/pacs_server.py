"""
PACS server
"""
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field
from typing import Annotated
import unicodedata
import sqlite3
import argparse
from contextlib import closing
from pathlib import Path

"""
Constants
"""
PACS_ROOT = Path(__file__).resolve().parent
CLEAN_PACS = PACS_ROOT / "clean-pacs"
CONDITIONED_PACS = PACS_ROOT / "conditioned-pacs"

READ_ONLY = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=False,
)

"""
Models
"""
class Patient(BaseModel):
    """One patient in the PACS."""

    id: str = Field(description="ID of the patient")
    name: str = Field(description="Full name, as SURNAMES^GIVEN")
    birth_date: str = Field(description="Date of birth, as YYYYMMDD")
    sex: str = Field(description="Sex: M (male), F (female) or O (other)")

class Study(BaseModel):
    """One study (imaging exam) of a patient."""

    uid: str = Field(description="Unique identifier (UID) of the study")
    accession_number: str = Field(description="Accession number of the exam, shared with the RIS")
    patient_id: str = Field(description="ID of the patient")
    date: str = Field(description="Date of the exam, as YYYYMMDD")
    description: str = Field(description="Name of the exam, free text set by the hospital")

class Series(BaseModel):
    """One series (set of images) of a study."""

    uid: str = Field(description="Unique identifier (UID) of the series")
    study_uid: str = Field(description="UID of the study it belongs to")
    number: int = Field(description="Position of the series in the exam")
    description: str = Field(description="Name the scanner gave the series, free text")
    modality: str = Field(description="Type of equipment, e.g. MR or CT")
    type: str = Field(description="ORIGINAL (from the scanner) or DERIVED (made from another series)")
    source_uid: str | None = Field(description="UID of the series it was made from, only if DERIVED")

"""
Helpers
"""
def namesInName(text: str) -> list[str]:
    """Split a name into plain capital words, without accents."""
    text = text.upper().replace("^", " ")
    letters = unicodedata.normalize("NFD", text)
    letters = [c for c in letters if unicodedata.category(c) != "Mn"]
    return "".join(letters).split() # ["SILVA", "COSTA", "JOAO"]

def connect(file: Path) -> sqlite3.Connection:
    """Open the PACS database, read-only."""
    db = sqlite3.connect(f"{file.as_uri()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db

"""
Tools
"""
def create_server(db_file: Path) -> MCPServer:
    """Build the PACS server for one database."""
    mcp = MCPServer("pacs")

    @mcp.tool(title="Search Patients", annotations=READ_ONLY)
    def search_patients(
        name: Annotated[str, Field(description="Full name or part of it, in complete words, e.g. 'João Silva'")],
    ) -> list[Patient]:
        """Search for patients in the PACS by name.

        Accents, capital letters and word order don't matter, but each word must be
        complete: "Joao Silva" finds SILVA COSTA^JOAO, "Silv" does not.

        Returns each patient's id, name (SURNAMES^GIVEN), birth_date (YYYYMMDD) and sex.
        An empty list means that no patient matched.
        """
        names = namesInName(name)
        if not names:
            raise ToolError("The name is empty. Give at least one full name or surname, e.g. 'Silva'.")
        with closing(connect(db_file)) as db:
            rows = db.execute("SELECT id, name, bd AS birth_date, sex FROM patients").fetchall()
        patients = [Patient(**row) for row in rows]
        return [p for p in patients if all(n in namesInName(p.name) for n in names)]

    @mcp.tool(title="Search Studies", annotations=READ_ONLY)
    def search_studies(
        patient_id: Annotated[str, Field(description="ID of the patient, e.g. '48201937', from search_patients")],
    ) -> list[Study]:
        """List a patient's studies (imaging exams), from newest to oldest.

        Returns each study's uid, accession_number, patient_id, date (YYYYMMDD) and description.
        An empty list means that the patient has no studies.
        """
        with closing(connect(db_file)) as db:
            patient = db.execute("SELECT id FROM patients WHERE id = ?", (patient_id,)).fetchone()
            if patient is None:
                raise ToolError(f"No patient has the id '{patient_id}'. Use search_patients to find the right id.")
            study_rows = db.execute(
                "SELECT uid, accession_number, patient_id, date, description FROM studies "
                "WHERE patient_id = ? ORDER BY date DESC, uid",
                (patient_id,),
            ).fetchall()

        return [Study(**row) for row in study_rows]


    @mcp.tool(title="Search Series", annotations=READ_ONLY)
    def search_series(
        study_uid: Annotated[str, Field(description="UID of the study, copied exactly from search_studies")]
    ) -> list[Series]:
        """List a study's series (the image sets acquired in the exam), in order of series number.

        Returns each series' uid, study_uid, number, description, modality, type
        (ORIGINAL if it came from the scanner, DERIVED if it was made from another series)
        and source_uid (the series it was made from, only if DERIVED). 
        An empty list means that the study has no series.
        """
        with closing(connect(db_file)) as db:
            study = db.execute("SELECT uid FROM studies WHERE uid = ?", (study_uid,)).fetchone()
            if study is None:
                raise ToolError(f"No study has the uid '{study_uid}'. Use search_studies to find the right uid.")
            series_rows = db.execute(
                "SELECT uid, study_uid, number, description, modality, type, source_uid FROM series "
                "WHERE study_uid = ? ORDER BY number",
                (study_uid,),
            ).fetchall()

        return [Series(**row) for row in series_rows]


    # TODO: STORE DERIVED TOOL

    return mcp

def main() -> None:
    parser = argparse.ArgumentParser(description="Serve a PACS over MCP.")
    parser.add_argument("--cond", action="store_true",
                        help="serve the conditioned PACS instead of the clean one")
    args = parser.parse_args()

    pacs = CONDITIONED_PACS if args.cond else CLEAN_PACS
    db_file = pacs / "pacs.db"
    if not db_file.is_file():
        parser.error(f"there is no PACS at {pacs}")

    create_server(db_file).run(transport="stdio")

if __name__ == "__main__":
    main()

