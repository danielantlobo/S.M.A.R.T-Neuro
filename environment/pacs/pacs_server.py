"""
PACS server
"""
from mcp.server import MCPServer
import unicodedata

mcp = MCPServer("pacs")

"""
Constants
"""
PATIENTS = [
    {"id": "11111111", "name": "SILVA COSTA^JOAO"},
    {"id": "22222222", "name": "SANTOS LOPES^MARIA"},
]

"""
Helpers
"""
def namesInName(text: str) -> list[str]:
    """Split a name into plain capital words, without accents."""
    text = text.upper().replace("^", " ")
    letters = unicodedata.normalize("NFD", text)
    letters = [c for c in letters if unicodedata.category(c) != "Mn"]
    return "".join(letters).split() # ["SILVA", "COSTA", "JOAO"]

"""
Tools
"""
@mcp.tool()
def search_patients(name: str) -> list[dict[str, str]]:
    """Search for patients in the PACS by name."""
    names = namesInName(name)
    return [p for p in PATIENTS if all(n in namesInName(p["name"]) for n in names)]

if __name__ == "__main__":
    mcp.run(transport="stdio")

