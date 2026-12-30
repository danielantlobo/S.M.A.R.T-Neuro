"""
PACS MCP client
"""
import asyncio
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

REPO_ROOT = Path(__file__).resolve().parents[2]
PACS_SERVER = REPO_ROOT / "environment" / "pacs" / "pacs_server.py"

async def main() -> None:
    server = StdioServerParameters(command=sys.executable, args=[str(PACS_SERVER)])

    async with Client(server) as client:
        result = await client.call_tool("search_patients", {"name": "Silva"})
        print("is_error:", result.is_error)
        print("content:", result.content)
        print("structured:", result.structured_content)

if __name__ == "__main__":
    asyncio.run(main())