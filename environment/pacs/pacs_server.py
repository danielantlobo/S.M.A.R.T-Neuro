"""
PACS server
"""
from mcp.server import MCPServer
import unicodedata
import sqlite3
from contextlib import closing
from pathlib import Path

mcp = MCPServer("pacs")

"""
Constants
"""
DB_FILE = Path(__file__).resolve().parent / "clean-pacs" / "pacs.db"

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
@mcp.tool()
def search_patients(name: str) -> list[dict[str, str]]:
    """Search for patients in the PACS by name."""
    names = namesInName(name)
    with closing(connect()) as db:
        rows = db.execute("SELECT id, name, bd, sex FROM patients").fetchall()
    patients = [dict(row) for row in rows]
    return [p for p in patients if all(n in namesInName(p["name"]) for n in names)]

if __name__ == "__main__":
    mcp.run(transport="stdio")

