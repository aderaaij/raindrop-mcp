"""Bookmark tools: search, CRUD, listing, bulk edit, audits, trash."""

import logging
from typing import Annotated, Literal

from fastmcp import FastMCP
from pydantic import Field

from app.client import (
    PAGE_SIZE,
    TRASH_COLLECTION,
    get_all_raindrops,
    request,
    slim_raindrop,
)

logger = logging.getLogger(__name__)

bookmarks_router = FastMCP(name="Bookmark Tools")

SkipCache = Annotated[
    bool | None,
    Field(description="Force a fresh fetch from the API, bypassing the local cache"),
]


def _build_search(search: str | None = None, tags: list[str] | None = None,
                  tag: str | None = None, important: bool | None = None,
                  duplicates: bool | None = None, broken: bool | None = None,
                  notag: bool | None = None, domain: str | None = None,
                  media: str | None = None, createdStart: str | None = None,
                  createdEnd: str | None = None) -> str:
    parts: list[str] = []
    if search:
        parts.append(search)
    for t in (tags or []) + ([tag] if tag else []):
        parts.append(f'#"{t}"')
    if important:
        parts.append("important:true")
    if broken:
        parts.append("broken:true")
    if duplicates:
        parts.append("duplicate:true")
    if notag:
        parts.append("notag:true")
    if domain:
        parts.append(f"site:{domain}")
    if media:
        parts.append(f"type:{media}")
    if createdStart:
        parts.append(f"created:>{createdStart[:10]}")
    if createdEnd:
        parts.append(f"created:<{createdEnd[:10]}")
    return " ".join(parts)


@bookmarks_router.tool
async def bookmark_search(
    search: Annotated[str | None, Field(description="Full-text search query")] = None,
    collection: Annotated[int | None, Field(description="Collection ID to search within")] = None,
    tags: Annotated[list[str] | None, Field(description="Tags to filter by")] = None,
    important: Annotated[bool | None, Field(description="Filter by important bookmarks")] = None,
    page: Annotated[int | None, Field(description="Page number for pagination")] = None,
    perPage: Annotated[int | None, Field(description="Items per page (max 50)")] = None,
    sort: Annotated[str | None, Field(description="Sort order (score, title, -created, created)")] = None,
    tag: Annotated[str | None, Field(description="Single tag to filter by")] = None,
    duplicates: Annotated[bool | None, Field(description="Include duplicate bookmarks")] = None,
    broken: Annotated[bool | None, Field(description="Include broken links")] = None,
    notag: Annotated[bool | None, Field(description="Filter by items without tags")] = None,
    highlight: Annotated[bool | None, Field(description="Only bookmarks with highlights")] = None,
    domain: Annotated[str | None, Field(description="Filter by domain")] = None,
    createdStart: Annotated[str | None, Field(description="Filter by creation date (start, ISO 8601)")] = None,
    createdEnd: Annotated[str | None, Field(description="Filter by creation date (end, ISO 8601)")] = None,
    media: Annotated[
        Literal["link", "article", "image", "video", "document", "audio"] | None,
        Field(description="Filter by media type"),
    ] = None,
    skipCache: SkipCache = None,
) -> dict:
    """Searches bookmarks with advanced filters, tags, and full-text search."""
    try:
        query = _build_search(search, tags, tag, important, duplicates, broken,
                              notag, domain, media, createdStart, createdEnd)
        params: dict = {
            "page": page or 0,
            "perpage": min(perPage or 25, PAGE_SIZE),
        }
        if query:
            params["search"] = query
        if sort:
            params["sort"] = sort
        data = await request("GET", f"/raindrops/{collection or 0}", params=params)
        items = data.get("items", [])
        if highlight:
            # No documented search operator for this — filter client-side.
            items = [r for r in items if r.get("highlights")]
        return {
            "count": data.get("count"),
            "page": params["page"],
            "perPage": params["perpage"],
            "items": [slim_raindrop(r) for r in items],
        }
    except Exception as e:
        logger.exception("bookmark_search failed")
        return {"error": str(e)}


@bookmarks_router.tool
async def bookmark_manage(
    url: Annotated[str, Field(description="Bookmark URL (used by create/update; ignored for delete)")],
    title: Annotated[str, Field(description="Bookmark title (used by create/update; ignored for delete)")],
    operation: Literal["create", "update", "delete"],
    tags: Annotated[list[str] | None, Field(description="Tags to set")] = None,
    important: Annotated[bool | None, Field(description="Mark as favorite")] = None,
    collectionId: Annotated[int | None, Field(description="Collection to place the bookmark in")] = None,
    description: Annotated[str | None, Field(description="Bookmark excerpt/description")] = None,
    id: Annotated[int | None, Field(description="Bookmark ID (required for update/delete)")] = None,
) -> dict:
    """Creates, updates, or deletes bookmarks. Use the operation parameter to specify the action."""
    try:
        if operation == "create":
            body: dict = {"link": url, "title": title, "pleaseParse": {}}
            if description is not None:
                body["excerpt"] = description
            if tags is not None:
                body["tags"] = tags
            if important is not None:
                body["important"] = important
            if collectionId is not None:
                body["collection"] = {"$id": collectionId}
            data = await request("POST", "/raindrop", json=body)
            return {"created": slim_raindrop(data["item"])}
        if id is None:
            return {"error": f"{operation} requires 'id'"}
        if operation == "update":
            body = {"link": url, "title": title}
            if description is not None:
                body["excerpt"] = description
            if tags is not None:
                body["tags"] = tags
            if important is not None:
                body["important"] = important
            if collectionId is not None:
                body["collection"] = {"$id": collectionId}
            data = await request("PUT", f"/raindrop/{id}", json=body)
            return {"updated": slim_raindrop(data["item"])}
        await request("DELETE", f"/raindrop/{id}")
        return {"deleted": id, "note": "moved to Trash (permanent if it was already in Trash)"}
    except Exception as e:
        logger.exception("bookmark_manage failed")
        return {"error": str(e)}


@bookmarks_router.tool
async def get_raindrop(
    id: Annotated[str, Field(min_length=1, description="Bookmark ID")],
    skipCache: SkipCache = None,
) -> dict:
    """Fetch a single Raindrop.io bookmark by ID."""
    try:
        data = await request("GET", f"/raindrop/{int(id)}")
        return {"item": slim_raindrop(data["item"], with_highlights=True)}
    except Exception as e:
        logger.exception("get_raindrop failed")
        return {"error": str(e)}


@bookmarks_router.tool
async def list_raindrops(
    collectionId: Annotated[int, Field(description="Collection ID to list bookmarks from (use 0 for All)")],
    page: Annotated[int | None, Field(description="Page number for pagination")] = None,
    perPage: Annotated[int | None, Field(description="Items per page (max 50)")] = None,
    sort: Annotated[str | None, Field(description="Sort order")] = None,
    skipCache: SkipCache = None,
) -> dict:
    """List Raindrop.io bookmarks for a collection with pagination."""
    try:
        params: dict = {"page": page or 0, "perpage": min(perPage or 25, PAGE_SIZE)}
        if sort:
            params["sort"] = sort
        data = await request("GET", f"/raindrops/{collectionId}", params=params)
        return {
            "count": data.get("count"),
            "page": params["page"],
            "perPage": params["perpage"],
            "items": [slim_raindrop(r) for r in data.get("items", [])],
        }
    except Exception as e:
        logger.exception("list_raindrops failed")
        return {"error": str(e)}


@bookmarks_router.tool
async def bulk_edit_raindrops(
    collectionId: Annotated[int, Field(description="Source collection ID where raindrops are currently located")],
    operation: Annotated[
        Literal["update", "remove", "move"], Field(description="Action to perform")
    ] = "update",
    toCollectionId: Annotated[int | None, Field(description="Target collection ID for 'move' operation")] = None,
    ids: Annotated[
        list[int] | None,
        Field(description="Array of raindrop IDs. If omitted for update, all in collection may be affected. Required for remove and move."),
    ] = None,
    important: Annotated[bool | None, Field(description="Mark as favorite (true/false)")] = None,
    tags: Annotated[list[str] | None, Field(description="Tags to set. Empty array removes all tags.")] = None,
) -> dict:
    """Bulk update, move, or remove bookmarks in a specific collection."""
    try:
        if operation in ("remove", "move") and not ids:
            return {"error": f"{operation} requires 'ids'"}
        if operation == "remove":
            data = await request("DELETE", f"/raindrops/{collectionId}", json={"ids": ids})
            return {"removed": data.get("modified", len(ids or [])), "note": "moved to Trash"}
        body: dict = {}
        if ids:
            body["ids"] = ids
        if operation == "move":
            if toCollectionId is None:
                return {"error": "move requires 'toCollectionId'"}
            body["collection"] = {"$id": toCollectionId}
        if important is not None:
            body["important"] = important
        if tags is not None:
            body["tags"] = tags
        if not body:
            return {"error": "update requires at least one of 'ids', 'important', 'tags'"}
        data = await request("PUT", f"/raindrops/{collectionId}", json=body)
        return {"modified": data.get("modified")}
    except Exception as e:
        logger.exception("bulk_edit_raindrops failed")
        return {"error": str(e)}


@bookmarks_router.tool
async def library_audit(
    details: Annotated[bool | None, Field(description="Include links to the identified bookmarks")] = None,
) -> dict:
    """Scans the entire library for broken links and duplicate bookmarks."""
    try:
        broken = await get_all_raindrops(0, search="broken:true")
        dups = await get_all_raindrops(0, search="duplicate:true")
        out: dict = {"brokenCount": len(broken), "duplicateCount": len(dups)}
        if details:
            brief = lambda r: {"_id": r.get("_id"), "title": r.get("title"), "link": r.get("link")}
            out["broken"] = [brief(r) for r in broken]
            out["duplicates"] = [brief(r) for r in dups]
        return out
    except Exception as e:
        logger.exception("library_audit failed")
        return {"error": str(e)}


@bookmarks_router.tool
async def empty_trash(
    confirm: Annotated[
        bool | None,
        Field(description="Set to true to actually perform the deletion. If false or omitted, returns counts of items to be deleted."),
    ] = None,
) -> dict:
    """Permanently delete all bookmarks currently in the trash collection. Requires 'confirm: true' to execute."""
    try:
        data = await request("GET", f"/raindrops/{TRASH_COLLECTION}", params={"perpage": 1})
        count = data.get("count", 0)
        if not confirm:
            return {"inTrash": count, "note": "dry run — pass confirm: true to permanently delete"}
        if count:
            await request("DELETE", f"/raindrops/{TRASH_COLLECTION}")
        return {"permanentlyDeleted": count}
    except Exception as e:
        logger.exception("empty_trash failed")
        return {"error": str(e)}


@bookmarks_router.tool
async def remove_duplicates(
    dryRun: Annotated[
        bool, Field(description="If true, only reports the number of duplicates found without deleting them.")
    ] = True,
    skipCache: SkipCache = None,
) -> dict:
    """Scans all collections and removes duplicate bookmarks (same URL, keeping the oldest) in batches of 50. Supports dry run to report counts without deleting."""
    try:
        items = await get_all_raindrops(0, sort="created")  # oldest first
        seen: set[str] = set()
        dup_ids: list[int] = []
        samples: list[dict] = []
        for r in items:
            link = r.get("link") or ""
            if link in seen:
                dup_ids.append(r["_id"])
                if len(samples) < 20:
                    samples.append({"_id": r["_id"], "title": r.get("title"), "link": link})
            else:
                seen.add(link)
        if dryRun:
            return {"duplicatesFound": len(dup_ids), "sample": samples,
                    "note": "dry run — pass dryRun: false to delete"}
        for i in range(0, len(dup_ids), 50):
            await request("DELETE", "/raindrops/0", json={"ids": dup_ids[i:i + 50]})
        return {"removed": len(dup_ids), "note": "moved to Trash"}
    except Exception as e:
        logger.exception("remove_duplicates failed")
        return {"error": str(e)}
