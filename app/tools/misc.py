"""Diagnostics and suggestion tools."""

import logging
import platform
import sys
from typing import Annotated

import fastmcp
from fastmcp import FastMCP
from pydantic import Field

from app.client import BASE_URL, fetch_collections, request
from app.config import settings

logger = logging.getLogger(__name__)

misc_router = FastMCP(name="Diagnostics & Suggestions")

_AI_NOTE = (
    "Suggestions come from Raindrop's native suggest endpoint; this server does "
    "not implement MCP-sampling-based AI refinement."
)


@misc_router.tool
async def diagnostics(
    includeEnvironment: Annotated[bool | None, Field(description="Include environment info")] = None,
) -> dict:
    """Diagnostics resource and runtime metadata."""
    try:
        out: dict = {
            "server": "raindrop-mcp",
            "implementation": "python-fastmcp-native-http",
            "fastmcp": fastmcp.__version__,
            "apiBase": BASE_URL,
            "configured": settings.is_configured(),
        }
        if includeEnvironment:
            out["environment"] = {
                "python": sys.version.split()[0],
                "platform": platform.platform(),
            }
        return out
    except Exception as e:
        logger.exception("diagnostics failed")
        return {"error": str(e)}


async def _suggest_for(url: str | None, raindropId: int | None) -> dict:
    if raindropId is not None:
        data = await request("GET", f"/raindrop/{raindropId}/suggest")
    elif url:
        data = await request("POST", "/raindrop/suggest", json={"link": url})
    else:
        raise ValueError("provide 'url' or 'raindropId'")
    return data.get("item") or {}


@misc_router.tool
async def get_suggestions(
    url: Annotated[str | None, Field(description="URL to get suggestions for")] = None,
    raindropId: Annotated[int | None, Field(description="Existing bookmark ID to get suggestions for")] = None,
    useAi: Annotated[bool, Field(description="Whether to use MCP Sampling to ask the AI for refined advice")] = True,
) -> dict:
    """Get suggestions for tags and collections for a specific URL or existing bookmark."""
    try:
        item = await _suggest_for(url, raindropId)
        suggested_ids = [c.get("$id") for c in item.get("collections") or []]
        titles = {}
        if suggested_ids:
            titles = {c["_id"]: c["title"] for c in await fetch_collections()}
        return {
            "tags": item.get("tags") or [],
            "collections": [
                {"_id": cid, "title": titles.get(cid)} for cid in suggested_ids
            ],
            "note": _AI_NOTE,
        }
    except Exception as e:
        logger.exception("get_suggestions failed")
        return {"error": str(e)}


@misc_router.tool
async def suggest_tags(
    url: Annotated[str, Field(description="The URL of the bookmark")],
    title: Annotated[str, Field(description="The title of the bookmark")],
    description: Annotated[str | None, Field(description="The description/excerpt")] = None,
) -> dict:
    """Suggests relevant tags for a bookmark based on its URL (via Raindrop's suggest endpoint)."""
    try:
        item = await _suggest_for(url, None)
        return {"tags": item.get("tags") or [], "note": _AI_NOTE}
    except Exception as e:
        logger.exception("suggest_tags failed")
        return {"error": str(e)}
