import json
import os
from contextlib import asynccontextmanager

from mcp.server.fastmcp import FastMCP
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from src.auth import verify_token
from src.database import (
    initialize_database,
    add_job as db_add_job,
    list_jobs as db_list_jobs,
    save_draft,
    list_drafts as db_list_drafts,
)


# Create the MCP server.
mcp = FastMCP(
    "Claude Job Application Assistant",
    stateless_http=True,
    json_response=True,
    host="0.0.0.0",
)


@mcp.tool()
async def add_job(
    title: str,
    company: str,
    job_url: str,
    location: str = "",
    source: str = "",
    description: str = "",
) -> str:
    """Save a job listing to the candidate's job database."""

    await db_add_job(
        title, company, job_url, location, source, description
    )
    return f"Job saved: {title} at {company}"


@mcp.tool()
async def list_jobs(limit: int = 50) -> str:
    """Show saved job listings."""

    jobs = await db_list_jobs(limit=max(1, min(limit, 100)))
    return json.dumps(jobs, indent=2)


@mcp.tool()
async def prepare_application(
    job_id: int,
    cover_letter: str = "",
    resume_notes: str = "",
    application_answers: str = "",
) -> str:
    """Create an application draft for the user to review. Does not submit it."""

    draft_id = await save_draft(
        job_id,
        cover_letter,
        resume_notes,
        application_answers,
    )

    return (
        f"Draft {draft_id} saved for review. "
        "No application has been submitted."
    )


@mcp.tool()
async def list_drafts(limit: int = 50) -> str:
    """List saved application drafts awaiting review."""

    drafts = await db_list_drafts(limit=max(1, min(limit, 100)))
    return json.dumps(drafts, indent=2)


@mcp.tool()
async def log_application_status(
    draft_id: int,
    status: str,
) -> str:
    """Update a draft's tracking status after the user reviews or submits it."""

    allowed_statuses = {
        "draft",
        "reviewed",
        "submitted",
        "interview",
        "rejected",
        "offer",
        "withdrawn",
    }

    if status not in allowed_statuses:
        return "Invalid status. Choose an allowed tracking status."

    import aiosqlite
    from src.database import DATABASE_PATH

    async with aiosqlite.connect(DATABASE_PATH) as db:
        cursor = await db.execute(
            """
            UPDATE application_drafts
            SET status = ?
            WHERE id = ?
            """,
            (status, draft_id),
        )
        await db.commit()

        if cursor.rowcount == 0:
            return f"No draft found with ID {draft_id}."

    return f"Draft {draft_id} status updated to {status}."


async def health_check(request: Request):
    """Public health check for Render."""
    return JSONResponse({"status": "healthy"})


@asynccontextmanager
async def lifespan(app):
    await initialize_database()

    async with mcp.session_manager.run():
        yield


# Build the web application and protect it with token authentication.
app = Starlette(
    routes=[
        Route("/health", health_check, methods=["GET"]),
        Mount("/", app=mcp.streamable_http_app()),
    ],
    lifespan=lifespan,
)


@app.middleware("http")
async def authenticate_requests(request, call_next):
    if request.url.path == "/health":
        return await call_next(request)

    authorization = request.headers.get("authorization", "")
    token = ""

    if authorization.startswith("Bearer "):
        token = authorization[len("Bearer "):].strip()

    if not verify_token(token):
        return JSONResponse(
            {"error": "Unauthorized"},
            status_code=401,
        )

    return await call_next(request)
