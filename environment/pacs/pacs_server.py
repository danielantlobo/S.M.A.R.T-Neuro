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
from contextlib import closing
from pathlib import Path

mcp = MCPServer("pacs")

"""
Constants
"""
DB_FILE = Path(__file__).resolve().parent / "clean-pacs" / "pacs.db"

READ_ONLY = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=False,
)

"""
Data structures
"""
class Patient(BaseModel):
    """One patient in the PACS."""

    id: str = Field(description="Hospital record number, 8 digits")
    name: str = Field(description="Full name, as SURNAMES^GIVEN")
    birth_date: str = Field(description="Date of birth, as YYYYMMDD")
    sex: str = Field(description="Sex: M (male), F (female) or O (other)")

class Study(BaseModel):
    """One study (imaging exam) of a patient."""

    accession_number: str = Field(description="Unique identifier of the study")
    patient_id: str = Field(description="Hospital record number of the patient, 8 digits")
    date: str = Field(description="Date of the exam, as YYYYMMDD")
    description: str = Field(description="Name of the exam, free text set by the hospital")


"""
Helpers
"""
def namesInName(text: str) -> list[str]:
    """Split a name into plain capital words, without accents."""
    text = text.upper().replace("^", " ")
    letters = unicodedata.normalize("NFD", text)
    letters = [c for c in letters if unicodedata.category(c) != "Mn"]
    return "".join(letters).split() # ["SILVA", "COSTA", "JOAO"]

def connect() -> sqlite3.Connection:
    """Open the PACS database, read-only."""
    db = sqlite3.connect(f"{DB_FILE.as_uri()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db

"""
Tools
"""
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
    with closing(connect()) as db:
        rows = db.execute("SELECT id, name, bd AS birth_date, sex FROM patients").fetchall()
    patients = [Patient(**row) for row in rows]
    return [p for p in patients if all(n in namesInName(p.name) for n in names)]

@mcp.tool(title="Search Studies", annotations=READ_ONLY)
def search_studies(
    patient_id: Annotated[str, Field(description="Hospital record number, 8 digits, from search_patients")],
) -> list[Study]:
    """List a patient's studies (imaging exams), from newest to oldest.

    Returns each study's accession_number, patient_id, date (YYYYMMDD) and description.
    An empty list means that the patient has no studies.
    """
    with closing(connect()) as db:
        patient = db.execute("SELECT id FROM patients WHERE id = ?", (patient_id,)).fetchone()
        if patient is None:
            raise ToolError(f"No patient has the id '{patient_id}'. Use search_patients to find the right id.")
        study_rows = db.execute(
            "SELECT accession_number, patient_id, date, description FROM studies "
            "WHERE patient_id = ? ORDER BY date DESC, accession_number",
            (patient_id,),
        ).fetchall()

    return [Study(**row) for row in study_rows]

        
# TODO: search_series
#@mcp.tool(title="...", annotations=READ_ONLY)
#def search_series() -> list[Series]:
#    ...

# TODO: retrieve_series
#@mcp.tool(title="...", annotations=READ_ONLY)
#def retrieve_series():
#    ...

# TODO: STORE DERIVED TOOL

if __name__ == "__main__":
    mcp.run(transport="stdio")

