"""Tag and highlight tools."""

import logging
from typing import Annotated, Literal

from fastmcp import FastMCP
from pydantic import Field

from app.client import request

logger = logging.getLogger(__name__)

tags_highlights_router = FastMCP(name="Tag & Highlight Tools")


@tags_highlights_router.tool
async def tag_manage(
    tagNames: Annotated[list[str], Field(description="Tag name(s) to act on")],
    operation: Literal["rename", "merge", "delete"],
    collectionId: Annotated[
        int | None, Field(description="Restrict to one collection (omit for the whole library)")
    ] = None,
    newName: Annotated[str | None, Field(description="New tag name (rename/merge target)")] = None,
) -> dict:
    """Renames, merges, or deletes tags. Use the operation parameter to specify the action."""
    try:
        path = f"/tags/{collectionId}" if collectionId is not None else "/tags"
        if operation in ("rename", "merge"):
            if not newName:
                return {"error": f"{operation} requires 'newName'"}
            await request("PUT", path, json={"tags": tagNames, "replace": newName})
            return {operation + "d": tagNames, "into": newName}
        await request("DELETE", path, json={"tags": tagNames})
        return {"deleted": tagNames}
    except Exception as e:
        logger.exception("tag_manage failed")
        return {"error": str(e)}


@tags_highlights_router.tool
async def highlight_manage(
    bookmarkId: Annotated[int, Field(description="Bookmark the highlight belongs to")],
    text: Annotated[str, Field(description="Highlight text (ignored for delete)")],
    operation: Literal["create", "update", "delete"],
    note: Annotated[str | None, Field(description="Note attached to the highlight")] = None,
    color: Annotated[str | None, Field(description="Highlight color (e.g. yellow, blue)")] = None,
    id: Annotated[
        str | int | None,
        Field(description="Highlight _id (required for update/delete)"),
    ] = None,
) -> dict:
    """Creates, updates, or deletes highlights. Use the operation parameter to specify the action.

    Highlights live on the bookmark: mutations are a PUT of the bookmark's
    `highlights` array (an entry with an `_id` edits it; empty text removes it).
    """
    try:
        if operation == "create":
            entry: dict = {"text": text}
            if note is not None:
                entry["note"] = note
            if color is not None:
                entry["color"] = color
        else:
            if id is None:
                return {"error": f"{operation} requires 'id'"}
            entry = {"_id": str(id)}
            if operation == "update":
                entry["text"] = text
                if note is not None:
                    entry["note"] = note
                if color is not None:
                    entry["color"] = color
            else:
                entry["text"] = ""  # empty text deletes the highlight
        data = await request("PUT", f"/raindrop/{bookmarkId}", json={"highlights": [entry]})
        highlights = (data.get("item") or {}).get("highlights", [])
        return {"operation": operation, "bookmarkId": bookmarkId, "highlights": highlights}
    except Exception as e:
        logger.exception("highlight_manage failed")
        return {"error": str(e)}
