"""
PACS server
"""
from mcp.server import MCPServer

mcp = MCPServer("pacs")

"""
Constants
"""
PATIENTS = [
    {"id": "11111111", "name": "SILVA COSTA^JOAO"},
    {"id": "22222222", "name": "SANTOS LOPES^MARIA"},
]

@mcp.tool()
def search_patients(name: str) -> list[dict[str, str]]:
    """Search for patients in the PACS by name."""
    return [p for p in PATIENTS if name.upper() in p["name"]]

if __name__ == "__main__":
    mcp.run(transport="stdio")

