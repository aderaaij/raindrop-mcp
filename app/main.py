"""raindrop MCP Server — main entry point.

Python FastMCP rewrite of @adeze/raindrop-mcp (tool-name/parameter parity),
serving streamable HTTP natively — no supergateway. The systemd user unit
`raindrop-mcp.service` runs it with MCP_TRANSPORT=http on port 8591.
Run it directly for local dev (stdio): uv run start
"""

import logging
import os
from datetime import date

from fastmcp import FastMCP

from app.config import settings
from app.tools.bookmarks import bookmarks_router
from app.tools.collections import collections_router
from app.tools.misc import misc_router
from app.tools.tags_highlights import tags_highlights_router

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

mcp = FastMCP(
    "raindrop-mcp",
    instructions=f"""
    Today's date is {date.today().isoformat()}.

    Raindrop.io bookmarks: collections, bookmarks, tags, highlights.
    Single-user system — no user-discovery step is needed.

    Collection IDs: 0 = all, -1 = Unsorted, -99 = Trash.
    Destructive sweeps (empty_trash, cleanup_collections, remove_duplicates)
    default to a dry run; pass confirm/dryRun explicitly to execute.
    """,
)

mcp.mount(collections_router)
mcp.mount(bookmarks_router)
mcp.mount(tags_highlights_router)
mcp.mount(misc_router)

logger.info("raindrop-mcp initialized. Configured: %s", settings.is_configured())


def main() -> None:
    """Entry point: stdio by default, native streamable HTTP when MCP_TRANSPORT=http."""
    transport = os.environ.get("MCP_TRANSPORT", "stdio").lower()
    if transport in ("http", "streamable-http"):
        mcp.run(
            transport="http",
            host=os.environ.get("MCP_HOST", "0.0.0.0"),
            port=int(os.environ.get("MCP_PORT", "8591")),
        )
    else:
        mcp.run()


if __name__ == "__main__":
    main()
